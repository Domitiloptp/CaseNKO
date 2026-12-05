from datetime import date

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import calculations as calc
from app import models as m
from app import schemas as s


def _get_project(
    db: Session,
    project_id: int,
    *,
    for_update: bool = False,
) -> m.Project:
    stmt = select(m.Project).where(m.Project.id == project_id)
    if for_update:
        stmt = stmt.with_for_update()

    project = db.scalar(stmt)
    if project is None:
        raise HTTPException(404, "Проект не найден")
    return project


def create_project(db: Session, data: s.ProjectCreate) -> s.ProjectCreated:
    with db.begin():
        project = m.Project(**data.model_dump())
        db.add(project)
        db.flush()
        return s.ProjectCreated.model_validate(project)


def update_project(
    db: Session,
    project_id: int,
    data: s.ProjectUpdate,
) -> s.ProjectCreated:
    with db.begin():
        project = _get_project(db, project_id, for_update=True)

        for field, new in data.model_dump().items():
            old = getattr(project, field)
            if old == new:
                continue

            # JSONB хранит даты в ISO-формате, числа — числами.
            history = m.ProjectHistory(
                project_id=project_id,
                field_name=field,
                old_value=old.isoformat() if isinstance(old, date) else old,
                new_value=new.isoformat() if isinstance(new, date) else new,
            )
            db.add(history)
            setattr(project, field, new)

        return s.ProjectCreated.model_validate(project)


def create_event(
    db: Session,
    project_id: int,
    data: s.EventCreate,
) -> s.EventCreated:
    with db.begin():
        _get_project(db, project_id)

        event = m.Event(
            project_id=project_id,
            **data.model_dump(exclude={"participants", "attachments"}),
            participants=[
                m.EventParticipant(**p.model_dump())
                for p in data.participants
            ],
            attachments=[
                m.EventAttachment(**a.model_dump(mode="json"))
                for a in data.attachments
            ],
        )
        db.add(event)
        db.flush()

        return s.EventCreated(
            id=event.id,
            participant_count=len(event.participants),
        )


def create_indicator(
    db: Session,
    project_id: int,
    data: s.IndicatorCreate,
) -> s.IndicatorCreated:
    with db.begin():
        event_id = db.scalar(
            select(m.Event.id).where(
                m.Event.id == data.event_id,
                m.Event.project_id == project_id,
            )
        )
        if event_id is None:
            raise HTTPException(404, "Мероприятие не найдено в указанном проекте")

        indicator = m.Indicator(**data.model_dump())
        db.add(indicator)
        db.flush()

        pct, warning = calc.deviation(indicator.value, indicator.target_value)
        return s.IndicatorCreated(
            **data.model_dump(exclude={"event_id"}),
            id=indicator.id,
            deviation_pct=pct,
            warning=warning,
        )


def create_report(db: Session, data: s.ReportCreate) -> s.ReportRead:
    with db.begin():
        # Проект, мероприятия и показатели читаются из одного снимка БД.
        db.connection(execution_options={"isolation_level": "REPEATABLE READ"})

        project = _get_project(db, data.project_id)
        in_period = (
            m.Event.project_id == project.id,
            m.Event.date.between(data.period_start, data.period_end),
        )

        events_query = select(
            m.Event.id,
            m.Event.title,
            m.Event.date,
            m.Event.description,
            m.Event.participants.any().label("has_participant"),
            m.Event.attachments.any().label("has_attachment"),
        ).where(*in_period)

        events = [
            calc.EventData(**row)
            for row in db.execute(events_query).mappings()
        ]

        indicators_query = (
            select(
                m.Indicator.id,
                m.Indicator.event_id,
                m.Indicator.name,
                m.Indicator.indicator_type,
                m.Indicator.value,
                m.Indicator.target_value,
                m.Indicator.unit,
            )
            .join(m.Event, m.Event.id == m.Indicator.event_id)
            .where(*in_period)
            .order_by(m.Indicator.id)
        )
        indicators = [
            calc.IndicatorData(**row)
            for row in db.execute(indicators_query).mappings()
        ]

        fields = (
            project.name,
            project.fpg_grant_id,
            project.start_date,
            project.end_date,
        )
        report = m.Report(
            **data.model_dump(),
            summary=calc.summarize(indicators).model_dump(),
            completeness_pct=calc.completeness_pct(fields, events, indicators),
        )
        db.add(report)
        db.flush()

        return s.ReportRead.model_validate(report)


def submit_report(db: Session, report_id: int) -> s.ReportRead:
    with db.begin():
        # Два одновременных submit проверят статус по очереди.
        report = db.scalar(
            select(m.Report)
            .where(m.Report.id == report_id)
            .with_for_update()
        )
        if report is None:
            raise HTTPException(404, "Отчёт не найден")
        if report.status == "утверждён":
            raise HTTPException(409, "Отчёт уже утверждён")
        if report.completeness_pct < 90:
            raise HTTPException(400, "Для утверждения нужна полнота не менее 90%")

        report.status = "утверждён"
        return s.ReportRead.model_validate(report)