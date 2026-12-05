import datetime as dt
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="ck_projects_name"),
        CheckConstraint(
            "fpg_grant_id ~ '^ФПГ-[0-9]{4}-[0-9]+$'",
            name="ck_projects_grant",
        ),
        CheckConstraint("end_date >= start_date", name="ck_projects_dates"),
        CheckConstraint("org_size BETWEEN 1 AND 50", name="ck_projects_org_size"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    fpg_grant_id: Mapped[str]
    start_date: Mapped[dt.date]
    end_date: Mapped[dt.date]
    org_size: Mapped[int]
    description: Mapped[str] = mapped_column(Text, server_default="")
    status: Mapped[str] = mapped_column(server_default="создан")


class ProjectHistory(Base):
    __tablename__ = "project_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    field_name: Mapped[str]

    # При записи истории даты переводим в ISO-строки, числа сохраняем числами.
    old_value: Mapped[str | int | None] = mapped_column(JSONB(none_as_null=True))
    new_value: Mapped[str | int | None] = mapped_column(JSONB(none_as_null=True))
    changed_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint("btrim(title) <> ''", name="ck_events_title"),
        Index("ix_events_project_date", "project_id", "date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    title: Mapped[str]
    date: Mapped[dt.date]
    location: Mapped[str]
    description: Mapped[str] = mapped_column(Text, server_default="")

    participants: Mapped[list["EventParticipant"]] = relationship(
        back_populates="event"
    )
    attachments: Mapped[list["EventAttachment"]] = relationship(
        back_populates="event"
    )


class EventParticipant(Base):
    __tablename__ = "event_participants"
    __table_args__ = (
        CheckConstraint(
            "pseudonym ~ '^P-[0-9A-Fa-f]{8}$'",
            name="ck_participants_pseudonym",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    pseudonym: Mapped[str] = mapped_column(String(10))
    category: Mapped[str]

    event: Mapped[Event] = relationship(back_populates="participants")


class EventAttachment(Base):
    __tablename__ = "event_attachments"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    file_name: Mapped[str]
    material_type: Mapped[str]
    url: Mapped[str] = mapped_column(Text)

    event: Mapped[Event] = relationship(back_populates="attachments")


class Indicator(Base):
    __tablename__ = "indicators"
    __table_args__ = (
        CheckConstraint(
            "indicator_type IN ('количественный', 'качественный')",
            name="ck_indicators_type",
        ),
        CheckConstraint(
            "indicator_type <> 'качественный' OR value BETWEEN 1 AND 5",
            name="ck_indicators_quality_range",
        ),
    )

    id: Mapped[str] = mapped_column(
        primary_key=True,
        default=lambda: f"ind_{uuid4().hex}",
    )
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    name: Mapped[str]
    indicator_type: Mapped[str]
    value: Mapped[Decimal]
    target_value: Mapped[Decimal | None]
    unit: Mapped[str]
    period: Mapped[str]


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint("period_end >= period_start", name="ck_reports_dates"),
        CheckConstraint(
            "completeness_pct BETWEEN 0 AND 100",
            name="ck_reports_completeness",
        ),
        CheckConstraint(
            "status IN ('черновик', 'утверждён')",
            name="ck_reports_status",
        ),
        CheckConstraint(
            "status <> 'утверждён' OR completeness_pct >= 90",
            name="ck_reports_submit_threshold",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    period_start: Mapped[dt.date]
    period_end: Mapped[dt.date]
    status: Mapped[str] = mapped_column(server_default="черновик")
    summary: Mapped[dict] = mapped_column(JSONB)
    completeness_pct: Mapped[int]