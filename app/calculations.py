from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from app.schemas import ReportSummary


@dataclass(frozen=True)
class EventData:
    id: int
    title: str
    date: date
    description: str
    has_participant: bool
    has_attachment: bool


@dataclass(frozen=True)
class IndicatorData:
    id: str
    event_id: int
    name: str
    indicator_type: str
    value: Decimal
    target_value: Decimal | None
    unit: str


def deviation(
    value: Decimal,
    target: Decimal | None,
) -> tuple[Decimal | None, str | None]:
    if target is None:
        return None, "Целевое значение не задано"
    if target == 0:
        return None, "Целевое значение равно нулю"

    pct = 100 * (value - target) / target
    if abs(pct) > 30:
        direction = "выше" if value > target else "ниже"
        return pct, f"Фактическое значение {direction} целевого более чем на 30%"

    return pct, None


def filled(value: object) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    return value is not None


def completeness_pct(
    project_fields: tuple[str, str, date, date],
    events: list[EventData],
    indicators: list[IndicatorData],
) -> int:
    if not events or not indicators:
        return 0

    event_ids = {event.id for event in events}
    passed = sum(filled(value) for value in project_fields)

    for event in events:
        passed += sum(filled(v) for v in (event.title, event.date, event.description))
        passed += event.has_participant + event.has_attachment

    for item in indicators:
        passed += sum(
            filled(v) for v in (item.name, item.indicator_type, item.value, item.unit)
        )
        passed += item.event_id in event_ids

    total = 4 + 5 * len(events) + 5 * len(indicators)
    pct = Decimal(100 * passed) / total
    return int(pct.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def summarize(indicators: list[IndicatorData]) -> ReportSummary:
    warnings = []
    with_target = 0

    for item in indicators:
        if item.target_value is not None and item.target_value != 0:
            with_target += 1

        _, warning = deviation(item.value, item.target_value)
        if warning:
            warnings.append(f"{item.name} ({item.id}): {warning}")

    return ReportSummary(
        indicators_total=len(indicators),
        indicators_with_target=with_target,
        warnings=warnings,
    )