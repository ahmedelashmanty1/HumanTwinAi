"""INC-05 rules without a database: the quick-add parser, the energy estimate, the day summary."""

import asyncio
import csv
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import httpx
import pytest

from app.assistant import evaluate, understand
from app.assistant.quick_add import duration_minutes, parse
from app.assistant.understand import build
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
        ("yesterday I slept from 11 pm to 7 am", (18, 23, 0), (19, 7, 0)),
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
        "I walked", "I slept well", "slept 6-7 hours", "my weight is 900", "stress 70",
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


# ---- free wording: rules, then a model whose every value is checked against the sentence ------------------------


@pytest.mark.parametrize(
    ("text", "km", "minutes"),
    [
        ("walked 5 km", "5.000", None), ("مشيت ٥ كيلو", "5.000", None), ("jogged 4k in 25 minutes", "4.000", 25),
        ("walked 2 miles", "3.219", None), ("مشيت نص كيلو", "0.5", None), ("walked 800 meters", "0.800", None),
    ],
)  # fmt: skip
def test_distance_is_read_and_a_missing_time_stays_unknown(text: str, km: str, minutes: int | None) -> None:
    r = one(text)
    assert r["distance_km"] == Decimal(km) and r.get("minutes") == minutes


@pytest.mark.parametrize(
    ("text", "days"), [("3 days ago I walked 30 minutes", 3), ("اول امبارح جريت نص ساعة", 2), ("من يومين مشيت ساعة", 2)]
)
def test_days_back_are_counted_by_the_rules(text: str, days: int) -> None:
    assert one(text)["at"] == NOW - timedelta(days=days)


@pytest.mark.parametrize(
    "text", ["اخويا وزنه ٨٠ كيلو", "my wife walked 30 minutes", "almost walked 30 minutes", "كنت همشي ٥ كيلو"]
)
def test_other_people_and_things_that_did_not_happen_never_reach_the_model(text: str) -> None:
    found = parse(text, NOW)
    assert found.records == [] and found.sure and found.reason


def form(topic: str = "records", **record: Any) -> dict[str, Any]:
    empty = dict.fromkeys(
        ("exercise", "name", "hours", "minutes", "distance", "distance_unit", "start", "end", "value", "unit")
    )
    return {"topic": topic, "records": [empty | {"day": "today"} | record] if record else []}


def test_a_number_the_sentence_does_not_say_is_refused() -> None:
    walk = {"kind": "exercise", "exercise": "walking"}
    assert build(form(**walk, distance=1.5, distance_unit="km"), "a little walk, 1 km", NOW).records == []
    assert build(form(**walk, minutes=45), "popped out for 30 minutes", NOW).records == []
    assert build(form(kind="weight", value=70, unit="kg"), "the scale was kind to me", NOW).records == []
    assert build(form(kind="sleep", start="23:00", end="07:00"), "slept till 7", NOW).records == []
    assert build(form(kind="symptom", name="migraine"), "my head hurts", NOW).records == []
    good = build(form(**walk, minutes=30), "popped out for thirty minutes", NOW)
    assert good.records[0]["minutes"] == 30 and good.read_by == "model"


def test_missing_amounts_are_asked_for_in_the_users_language() -> None:
    assert "How long" in (build(form(kind="sleep"), "I slept badly", NOW).reason or "")
    assert "كام من ١٠" in (build(form(kind="stress"), "انا متوتر اوي", NOW).reason or "")
    wish = form("not_happened", kind="weight", value=60, unit="kg")
    assert build(wish, "I wish I was 60", NOW).records == []


def test_a_broken_reply_proposes_nothing() -> None:
    half: dict[str, Any] = {"topic": "records", "records": [{"kind": "sleep"}]}
    for bad in ({}, half, {"topic": "records", "records": ["x"]}):
        assert build(bad, "slept 6 hours", NOW).records == []


def test_the_model_gets_only_the_sentence_and_a_failure_is_honest(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[str] = []

    async def chat(_s: Any, text: str) -> str:
        sent.append(text)
        raise httpx.ConnectError("down")

    monkeypatch.setattr(understand, "_chat", chat)
    monkeypatch.setattr(understand, "model_ready", lambda _s: True)
    found = asyncio.run(understand.understand("popped out for a wander, 30 minutes", NOW))
    assert sent == ["popped out for a wander, 30 minutes"] and found.records == [] and found.reason
    assert asyncio.run(understand.understand("walked 5 km", NOW)).read_by == "rules" and len(sent) == 1


def test_the_rules_alone_propose_nothing_false_on_the_whole_sentence_set() -> None:
    with evaluate.FILE.open(encoding="utf-8", newline="") as f:
        read = [(r, parse(r["text"], evaluate.NOW)) for r in csv.DictReader(f)]
    wrong = [r["text"] for r, p in read if p.sure and evaluate.judge(r["expected"], p) == "wrong"]
    assert wrong == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("نمت امبارح من ١١ ل ٦ ونص", ("2026-12-18T23:00", "2026-12-19T06:30")),
        ("I slept yesterday from 11 pm to 7", ("2026-12-18T23:00", "2026-12-19T07:00")),
        ("slept last night from 11 to quarter to 7", ("2026-12-18T23:00", "2026-12-19T06:45")),
        ("نمت من ١٢ ونص ل ٨ الا ربع", ("2026-12-19T00:30", "2026-12-19T07:45")),
        ("I slept yesterday from 1 am to 8 am", ("2026-12-18T01:00", "2026-12-18T08:00")),
        ("مشيت ٣ كيلو ونص", Decimal("3.500")),
        ("walked 5 and a half km", Decimal("5.500")),
        ("وزني ٦٩ ونص", Decimal("69.5")),
        ("مشيت ٣ كيلو وربع", Decimal("3.250")),
    ],
)
def test_a_spoken_half_is_never_dropped(text: str, expected: Any) -> None:
    p = parse(text, NOW)
    assert p.sure and len(p.records) == 1
    r = p.records[0]
    got = (
        tuple(r[k].strftime("%Y-%m-%dT%H:%M") for k in ("start", "end"))
        if "start" in r
        else r.get("distance_km", r.get("weight_kg"))
    )
    assert got == expected


def test_the_rules_step_aside_when_a_fraction_is_left_over() -> None:
    assert not parse("8000 خطوة ونص", NOW).sure
    assert not parse("walked 5 km in quarter", NOW).sure


def test_night_words_and_short_units_are_read_as_people_mean_them() -> None:
    def start(text: str) -> tuple[int, int]:
        p = parse(text, NOW)
        assert p.sure
        return p.records[0]["start"].hour, p.records[0]["end"].hour

    assert start("نمت الساعة ١٢ بليل وصحيت الساعة ٨ الصبح") == (0, 8)
    assert start("نمت من ٢ بليل ل ٩ الصبح") == (2, 9)
    assert start("نمت من ١٠ بليل ل ٦ الصبح") == (22, 6)
    swim = parse("swam 500 m", NOW)
    assert swim.sure and "minutes" not in swim.records[0] and swim.records[0]["distance_km"] == Decimal("0.500")
    for unclear in ("walked 30 m", "walked 30 minutes twice", "مشيت ٣٠ دقيقة مرتين"):
        assert not parse(unclear, NOW).sure


@pytest.mark.parametrize(
    ("text", "minutes"),
    [
        ("مشيت خمستاشر دقيقة", 15),
        ("مشيت خمسة وعشرين دقيقة", 25),
        ("مشيت خمسه و تلاتين دقيقه", 35),
        ("ran fourteen minutes", 14),
    ],
)
def test_spoken_numbers(text: str, minutes: int) -> None:
    p = parse(text, NOW)
    assert p.sure and p.records[0]["minutes"] == minutes


def test_the_model_cannot_add_a_pace_and_a_nap_is_in_the_afternoon() -> None:
    walk = form(kind="exercise", exercise="walking_brisk", hours=1, minutes=20)
    assert build(walk, "walked 1h20", NOW).records[0]["exercise"] == "walking"
    assert build(walk, "fast walk, 1 hour 20", NOW).records[0]["exercise"] == "walking_brisk"
    nap = build(form(kind="sleep", start="02:00", end="04:00"), "took a nap from 2 to 4", NOW.replace(hour=20))
    assert nap.records[0]["start"].hour == 14
