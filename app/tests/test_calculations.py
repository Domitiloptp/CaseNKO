from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from app.calculations import (
    EventData,
    IndicatorData,
    completeness_pct,
    deviation,
    summarize,
)


DAY = date(2026, 12, 4)
PROJECT = ("Школа", "ФПГ-2026-1", DAY, DAY)

EVENT = EventData(
    id=1,
    title="Занятие",
    date=DAY,
    description="Описание",
    has_participant=True,
    has_attachment=True,
)

ITEM = IndicatorData(
    id="ind_1",
    event_id=1,
    name="Посещения",
    indicator_type="количественный",
    value=Decimal("0"),
    target_value=None,
    unit="шт",
)


@pytest.mark.parametrize(
    "value, expected, warns",
    [
        ("5", "-50", True),
        ("7", "-30", False),
        ("13", "30", False),
        ("6.99", "-30.1", True),
        ("13.01", "30.1", True),
        ("10", "0", False),
    ],
)
def test_deviation(value, expected, warns):
    pct, warning = deviation(Decimal(value), Decimal("10"))

    assert pct == Decimal(expected)
    assert bool(warning) == warns


@pytest.mark.parametrize("target", [None, Decimal("0")])
def test_invalid_target(target):
    pct, warning = deviation(Decimal("5"), target)

    assert pct is None
    assert warning


@pytest.mark.parametrize(
    "event, item, expected",
    [
        (EVENT, ITEM, 100),
        (replace(EVENT, description=" "), ITEM, 93),
        (replace(EVENT, description="", has_attachment=False), ITEM, 86),
        (replace(EVENT, has_participant=False), ITEM, 93),
        (EVENT, replace(ITEM, event_id=99), 93),
    ],
)
def test_completeness(event, item, expected):
    assert completeness_pct(PROJECT, [event], [item]) == expected


@pytest.mark.parametrize(
    "events, items",
    [
        ([], []),
        ([EVENT], []),
        ([], [ITEM]),
    ],
)
def test_empty_period(events, items):
    assert completeness_pct(PROJECT, events, items) == 0


def test_summary_counts_only_usable_targets():
    items = [
        ITEM,
        replace(ITEM, id="ind_2", target_value=Decimal("0")),
        replace(
            ITEM,
            id="ind_3",
            value=Decimal("10"),
            target_value=Decimal("10"),
        ),
    ]

    summary = summarize(items)

    assert summary.indicators_total == 3
    assert summary.indicators_with_target == 1
    assert len(summary.warnings) == 2