import subprocess
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from testcontainers.community.postgres import PostgresContainer


PROJECTS = "/api/v1/projects"
REPORTS = "/api/v1/reports"

CARD = {
    "name": "Школа",
    "fpg_grant_id": "ФПГ-2026-1",
    "start_date": "2026-12-01",
    "end_date": "2026-12-31",
    "org_size": 5,
    "description": "Тест",
}

EVENT = {
    "title": "Занятие",
    "date": "2026-12-04",
    "location": "Зал",
    "description": "Описание",
    "participants": [
        {"pseudonym": "P-12ab34CD", "category": "волонтёр"},
    ],
    "attachments": [
        {
            "file_name": "plan.pdf",
            "material_type": "план",
            "url": "https://example.org/plan.pdf",
        },
    ],
}

ITEM = {
    "name": "Посещения",
    "indicator_type": "количественный",
    "value": 5,
    "target_value": 10,
    "unit": "шт",
    "period": "месяц",
}


@pytest.fixture(scope="module")
def api():
    """Одна временная PostgreSQL на весь файл. Каждый тест создаёт свой проект."""
    with PostgresContainer("postgres:16-alpine") as pg, pytest.MonkeyPatch.context() as mp:
        url = pg.get_connection_url()
        mp.setenv("DATABASE_URL", url)

        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            check=True,
        )

        # Settings читает DATABASE_URL при импорте приложения.
        from app.database import get_db
        from app.main import app

        engine = create_engine(url)

        def test_session():
            with Session(engine) as db:
                yield db

        mp.setitem(app.dependency_overrides, get_db, test_session)
        try:
            with TestClient(app) as client:
                yield client, engine
        finally:
            engine.dispose()


def create(client, path, body):
    response = client.post(path, json=body)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def project(api):
    client, _ = api
    return create(client, PROJECTS, CARD)["id"]


def report(client, project_id, start="2026-12-04", end="2026-12-04"):
    return create(
        client,
        REPORTS,
        {
            "project_id": project_id,
            "period_start": start,
            "period_end": end,
        },
    )


@pytest.mark.parametrize(
    "change",
    [
        {"fpg_grant_id": "ABC-123"},
        {"org_size": 0},
        {"org_size": 51},
        {"end_date": "2026-11-30"},
    ],
)
def test_invalid_project(api, change):
    client, _ = api

    response = client.post(PROJECTS, json=CARD | change)

    assert response.status_code == 422


def test_history_only_records_changes(api, project):
    client, engine = api
    updated = CARD | {"name": "Новое название", "org_size": 8}

    for _ in range(2):
        response = client.put(f"{PROJECTS}/{project}", json=updated)
        assert response.status_code == 200

    with engine.connect() as conn:
        rows = conn.execute(
            text("""
                SELECT field_name, old_value, new_value, changed_at
                FROM project_history
                WHERE project_id = :id
                ORDER BY field_name
            """),
            {"id": project},
        ).all()

    assert [(r.field_name, r.old_value, r.new_value) for r in rows] == [
        ("name", "Школа", "Новое название"),
        ("org_size", 5, 8),
    ]
    assert all(r.changed_at is not None for r in rows)


@pytest.mark.parametrize(
    "change",
    [
        {"title": " "},
        {"date": ""},
        {"participants": [{"pseudonym": "P-1234GGGG", "category": "гость"}]},
        {"participants": [EVENT["participants"][0] | {"full_name": "Тестовое имя"}]},
    ],
)
def test_invalid_event(api, project, change):
    client, _ = api

    response = client.post(f"{PROJECTS}/{project}/events", json=EVENT | change)

    assert response.status_code == 422


def test_report_period_and_submit(api, project):
    client, _ = api
    other = create(client, PROJECTS, CARD)["id"]

    # В отчёт должны попасть только 4 и 5 декабря первого проекта.
    cases = [
        (project, "2026-12-03"),
        (project, "2026-12-04"),
        (project, "2026-12-05"),
        (project, "2026-12-06"),
        (other, "2026-12-04"),
    ]
    for project_id, day in cases:
        path = f"{PROJECTS}/{project_id}"
        event = create(
            client,
            path + "/events",
            EVENT | {"date": day, "description": ""},
        )
        assert event["participant_count"] == 1

        item = create(client, path + "/indicators", ITEM | {"event_id": event["id"]})
        assert item["deviation_pct"] == -50
        assert item["warning"]

    draft = report(client, project, "2026-12-04", "2026-12-05")

    assert draft["status"] == "черновик"
    assert draft["completeness_pct"] == 92  # Два пустых описания: 22 из 24.
    assert draft["summary"]["indicators_total"] == 2
    assert draft["summary"]["indicators_with_target"] == 2
    assert len(draft["summary"]["warnings"]) == 2

    path = f"{REPORTS}/{draft['id']}/submit"
    submitted = client.post(path)
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "утверждён"
    assert client.post(path).status_code == 409


@pytest.mark.parametrize("pct, expected", [(89, 400), (90, 200)])
def test_submit_threshold(api, project, pct, expected):
    client, engine = api
    draft = report(client, project)
    assert draft["completeness_pct"] == 0

    # Задаём граничную полноту снимка, чтобы отдельно проверить правило submit.
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE reports SET completeness_pct = :pct WHERE id = :id"),
            {"pct": pct, "id": draft["id"]},
        )

    response = client.post(f"{REPORTS}/{draft['id']}/submit")
    assert response.status_code == expected

    with engine.connect() as conn:
        saved_status = conn.scalar(
            text("SELECT status FROM reports WHERE id = :id"),
            {"id": draft["id"]},
        )
    assert saved_status == ("черновик" if pct == 89 else "утверждён")


def test_foreign_keys_and_errors(api, project):
    client, _ = api
    path = f"{PROJECTS}/{project}"
    event = create(client, path + "/events", EVENT)
    other = create(client, PROJECTS, CARD)["id"]

    # Существующее мероприятие другого проекта.
    payload = ITEM | {"event_id": event["id"]}
    assert client.post(f"{PROJECTS}/{other}/indicators", json=payload).status_code == 404

    # Несуществующие мероприятие, проект и отчёт.
    assert client.post(path + "/indicators", json=ITEM | {"event_id": -1}).status_code == 404
    assert client.post(f"{PROJECTS}/-1/events", json=EVENT).status_code == 404
    assert client.put(f"{PROJECTS}/-1", json=CARD).status_code == 404
    assert client.post(f"{REPORTS}/-1/submit").status_code == 404

    dates = {"period_start": "2026-12-04", "period_end": "2026-12-04"}
    assert client.post(REPORTS, json=dates | {"project_id": -1}).status_code == 404

    invalid = dates | {"project_id": project, "period_end": "2026-12-03"}
    assert client.post(REPORTS, json=invalid).status_code == 422


@pytest.mark.parametrize("value, expected", [(0, 422), (1, 201), (5, 201), (6, 422)])
def test_quality_range(api, project, value, expected):
    client, _ = api
    path = f"{PROJECTS}/{project}"
    event = create(client, path + "/events", EVENT)
    data = ITEM | {
        "event_id": event["id"],
        "indicator_type": "качественный",
        "value": value,
    }

    assert client.post(path + "/indicators", json=data).status_code == expected


@pytest.mark.parametrize("target_fields", [{}, {"target_value": None}, {"target_value": 0}])
def test_optional_target_in_report(api, project, target_fields):
    client, _ = api
    path = f"{PROJECTS}/{project}"
    event = create(client, path + "/events", EVENT)
    data = ITEM | {"event_id": event["id"]}
    del data["target_value"]

    item = create(client, path + "/indicators", data | target_fields)
    assert item["deviation_pct"] is None
    assert item["warning"]

    draft = report(client, project)
    assert draft["completeness_pct"] == 100
    assert draft["summary"]["indicators_with_target"] == 0
    assert len(draft["summary"]["warnings"]) == 1