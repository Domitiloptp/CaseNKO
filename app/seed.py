from datetime import date

from sqlalchemy import select, text

from app.database import SessionLocal
from app.models import Event, EventAttachment, EventParticipant, Indicator, Project


def seed() -> None:
    day = date(2026, 12, 4)
    marker = "ind_demo_consultations"

    with SessionLocal.begin() as db:
        # Два одновременных запуска загружают пример по очереди.
        db.execute(text("SELECT pg_advisory_xact_lock(6041201)"))

        project_id = db.scalar(
            select(Event.project_id)
            .join(Indicator, Indicator.event_id == Event.id)
            .where(Indicator.id == marker)
        )

        if project_id is None:
            project = Project(
                name="Демо: школа волонтёров",
                fpg_grant_id="ФПГ-2026-1",
                start_date=day,
                end_date=day,
                org_size=5,
            )
            db.add(project)
            db.flush()
            project_id = project.id

            event = Event(
                project_id=project_id,
                title="Консультации",
                date=day,
                location="Онлайн",
                description="Встреча волонтёров",
                participants=[
                    EventParticipant(pseudonym="P-1234ABCD", category="волонтёр"),
                ],
                attachments=[
                    EventAttachment(
                        file_name="plan.pdf",
                        material_type="план",
                        url="https://example.org/plan.pdf",
                    ),
                ],
            )
            db.add(event)
            db.flush()

            db.add(
                Indicator(
                    id=marker,
                    event_id=event.id,
                    name="Консультации",
                    indicator_type="количественный",
                    value=5,
                    target_value=10,
                    unit="шт",
                    period="месяц",
                )
            )

    print(f"Демопроект: project_id={project_id}, период отчёта {day}", flush=True)


if __name__ == "__main__":
    seed()