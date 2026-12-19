"""INC-05 rules without a database: the quick-add parser, the energy estimate, the day summary."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest

from app.assistant.quick_add import duration_minutes, parse
from app.records.met import estimate, get_activities

CAIRO = timezone(timedelta(hours=2))
NOW = datetime(2026, 12, 19, 10, 30, tzinfo=CAIRO)
BORN = date(1996, 5, 1)


def one(text: str) -> dict[str, Any]:
    found = parse(text, NOW)
    assert len(found.records) == 1, (text, found)
    return found.records[0]


@pytest.mark.parametrize(
    ("text", "kg"),
    [
        ("my weight is 69", "69.0"), ("I weigh 70.5 kg", "70.5"), ("weight: 68,4", "68.4"), ("وزني ٦٩", "69.0"),
        ("وزني النهاردة ٧٠٫٥ كيلو", "70.5"), ("I weigh 150 lbs", "68.0"),
    ],
)  # fmt: skip
def test_weight(text: str, kg: str) -> None:
    assert one(text) == {"record_type": "weight", "weight_kg": Decimal(kg), "at": NOW}


@pytest.mark.parametrize(
    ("text", "minutes"),
    [
        ("I slept 6 hours", 360), ("slept six hours", 360), ("I had 7.5 hours of sleep", 450),
        ("i slept 6 hours and 30 minutes", 390), ("نمت ٦ ساعات", 360), ("نمت ست ساعات", 360),
        ("نمت ٦ ساعات ونص", 390), ("نمت ساعتين", 120),
    ],
)  # fmt: skip
def test_sleep_duration_the_gap_in_the_legacy_parser(text: str, minutes: int) -> None:
    assert one(text) == {"record_type": "sleep", "minutes": minutes, "at": NOW}


@pytest.mark.parametrize(
    ("text", "start", "end"),
    [
        ("I slept from 11 pm to 7 am", (18, 23, 0), (19, 7, 0)), ("slept 11:30 to 7", (18, 23, 30), (19, 7, 0)),
        ("slept 11 p.m. to 7 a.m.", (18, 23, 0), (19, 7, 0)), ("I slept from 1 to 9", (19, 1, 0), (19, 9, 0)),
        ("slept from 12 to 8", (19, 0, 0), (19, 8, 0)), ("نمت من ١١ لـ ٧", (18, 23, 0), (19, 7, 0)),
        ("نمت من ١١:٣٠ بليل ل ٧ الصبح", (18, 23, 30), (19, 7, 0)),
        ("yesterday I slept from 11 pm to 7 am", (17, 23, 0), (18, 7, 0)),
    ],
)  # fmt: skip
def test_sleep_interval_crosses_midnight(text: str, start: tuple[int, ...], end: tuple[int, ...]) -> None:
    r = one(text)
    assert (r["start"], r["end"]) == (
        datetime(2026, 12, *start, tzinfo=CAIRO), datetime(2026, 12, *end, tzinfo=CAIRO),
    )  # fmt: skip


@pytest.mark.parametrize(
    ("text", "exercise", "minutes"),
    [
        ("walked 30 minutes", "walking", 30), ("I went for a brisk walk for half an hour", "walking_brisk", 30),
        ("ran for 1 hour", "running", 60), ("مشيت ٣٠ دقيقة", "walking", 30), ("مشيت نص ساعة", "walking", 30),
        ("اتمرنت ساعة ونص", "gym", 90),
        ("جريت ربع ساعة", "running", 15), ("played football for 90 min", "football", 90),
    ],
)  # fmt: skip
def test_exercise(text: str, exercise: str, minutes: int) -> None:
    r = one(text)
    assert (r["exercise"], r["minutes"], r["time_known"]) == (exercise, minutes, False)


def test_steps_stress_energy_and_several_at_once() -> None:
    assert one("8,000 steps")["steps"] == 8000
    assert one("walked 10k steps yesterday") == {
        "record_type": "steps", "steps": 10000, "at": NOW - timedelta(days=1),
    }  # fmt: skip
    assert one("مشيت ٥٠٠٠ خطوة")["steps"] == 5000
    assert one("my stress is 7 out of 10")["score"] == 7
    assert one("energy 4")["record_type"] == "energy"
    kinds = [r["record_type"] for r in parse("my weight is 69, walked 30 minutes and slept 6 hours", NOW).records]
    assert kinds == ["weight", "exercise", "sleep"]
    assert [r["record_type"] for r in parse("نمت ٧ ساعات ومشيت ٣٠ دقيقة", NOW).records] == ["sleep", "exercise"]


@pytest.mark.parametrize(
    "text",
    [
        "I didn't walk 30 minutes", "I want to weigh 60", "my goal weight is 60", "I will walk 30 minutes",
        "did I sleep 6 hours?", "my weight was 80 last year", "مانمتش ٦ ساعات", "عايز وزني ٦٠", "هدفي وزني ٦٠",
        "I walked", "walked 5 km", "I slept well", "slept 6-7 hours", "my weight is 900", "stress 70",
        "my stress is 3 out of 5", "hello", "slept from 11 pm to 11 am", "my weight is 69 and I slept badly",
    ],
)  # fmt: skip
def test_unclear_negated_or_planned_sentences_propose_nothing(text: str) -> None:
    found = parse(text, NOW)
    assert found.records == [] and found.reason


@pytest.mark.parametrize(
    ("text", "hint"),
    [
        ("I ate koshari", "meal"),
        ("اكلت كشري", "meal"),
        ("I'm allergic to milk", "allergy"),
        ("I took a pill", "medicine"),
    ],
)
def test_other_topics_point_to_their_screen(text: str, hint: str) -> None:
    found = parse(text, NOW)
    assert found.records == [] and found.hint == hint


def test_duration_needs_a_unit() -> None:
    assert duration_minutes("30") is None and duration_minutes("0 minutes") is None


def test_energy_estimate_follows_the_cited_value_and_says_so() -> None:
    e = estimate("walking", 30, 62, BORN, NOW.date())
    assert e.kcal == round(3.8 * 62 * 0.5) and e.source is not None
    assert "Estimate" in e.method and "3.8 MET" in e.method and "62 kg" in e.method
    assert e.source["url"] == "https://pacompendium.com/walking/" and "17190" in e.source["name"]


def test_no_estimate_outside_the_source_or_without_the_inputs() -> None:
    day = NOW.date()
    assert estimate("other", 30, 62, BORN, day).kcal is None
    assert estimate("walking", 30, None, BORN, day).kcal is None
    assert estimate("walking", 30, 62, None, day).kcal is None
    assert estimate("walking", 30, 62, date(2010, 1, 1), day).kcal is None  # 16
    old = estimate("walking", 30, 62, date(1960, 1, 1), day)  # 66
    assert old.kcal is None and "19 to 59" in old.method


def test_every_activity_value_is_sourced() -> None:
    for a in get_activities().values():
        assert a.met > 0 and a.code and a.url.startswith("https://pacompendium.com/") and a.doi and a.age_max == 59
