import datetime as dt
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    FiniteFloat,
    HttpUrl,
    StringConstraints,
    model_validator,
)


NonBlank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
IndicatorType = Literal["количественный", "качественный"]
ReportStatus = Literal["черновик", "утверждён"]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OrmRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

class ProjectCard(InputModel):
    name: NonBlank
    fpg_grant_id: str = Field(pattern=r"^ФПГ-[0-9]{4}-[0-9]+$")
    start_date: dt.date
    end_date: dt.date
    org_size: int = Field(strict=True, ge=1, le=50)
    description: str = ""

    @model_validator(mode="after")
    def check_dates(self) -> Self:
        if self.end_date < self.start_date:
            raise ValueError("end_date раньше start_date")
        return self


class ProjectCreate(ProjectCard):
    pass


class ProjectUpdate(ProjectCard):
    pass


class ProjectCreated(OrmRead):
    id: int
    status: str


# Мероприятия, обезличенные участники и подтверждающие материалы.


class EventParticipantCreate(InputModel):
    pseudonym: str = Field(pattern=r"^P-[0-9A-Fa-f]{8}$")
    category: NonBlank


class EventAttachmentCreate(InputModel):
    file_name: NonBlank
    material_type: NonBlank
    url: HttpUrl


class EventCreate(InputModel):
    title: NonBlank
    date: dt.date
    location: str
    description: str = ""
    participants: list[EventParticipantCreate] = Field(default_factory=list)
    attachments: list[EventAttachmentCreate] = Field(default_factory=list)


class EventCreated(BaseModel):
    id: int
    participant_count: int = Field(ge=0)


# Показатели. В расчётах используем Decimal, в ответе отдаём JSON-числа.


class IndicatorCreate(InputModel):
    name: NonBlank
    indicator_type: IndicatorType
    value: Decimal
    target_value: Decimal | None = None
    unit: NonBlank
    period: NonBlank
    event_id: int

    @model_validator(mode="after")
    def check_quality_range(self) -> Self:
        if self.indicator_type == "качественный" and not 1 <= self.value <= 5:
            raise ValueError("Для качественного показателя value должно быть от 1 до 5")
        return self


class IndicatorCreated(BaseModel):
    id: str
    name: str
    indicator_type: IndicatorType
    value: FiniteFloat
    target_value: FiniteFloat | None
    unit: str
    period: str
    deviation_pct: FiniteFloat | None
    warning: str | None


# Отчёты. ReportRead подходит и для создания черновика, и для submit.


class ReportCreate(InputModel):
    project_id: int
    period_start: dt.date
    period_end: dt.date

    @model_validator(mode="after")
    def check_dates(self) -> Self:
        if self.period_end < self.period_start:
            raise ValueError("period_end раньше period_start")
        return self


class ReportSummary(BaseModel):
    indicators_total: int = Field(ge=0)
    indicators_with_target: int = Field(ge=0)
    warnings: list[str]


class ReportRead(OrmRead):
    id: int
    status: ReportStatus
    summary: ReportSummary
    completeness_pct: int = Field(ge=0, le=100)