"""Quick add (INC-05 groundwork for the assistant): one short sentence in English or Egyptian Arabic -> daily records.

Fixed rules only, no language model. Ported and extended from the legacy demo's chat.py, which did not parse a sleep
duration. The result is a proposal: the app shows it and the user saves it through the ordinary daily-record service.
A sentence that is a question, a plan, a negation or about another time is not turned into a record.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

LB = Decimal("0.45359237")  # exact by definition
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫", "01234567890123456789.")
_ARABIC = re.compile(r"[\u0600-\u06FF]")
B, E = r"(?<![\w])", r"(?![\w])"
N = r"(\d+(?:[.,]\d+)?)"

Hint = Literal["meal", "allergy", "medicine"]


@dataclass
class Parsed:
    language: str
    records: list[dict[str, Any]] = field(default_factory=list)
    hint: Hint | None = None  # what the sentence seems to be about, when that has its own screen
    reason: str | None = None  # why nothing was proposed


def language_of(text: str) -> str:
    return "ar" if _ARABIC.search(text) else "en"


def clean(text: str) -> str:
    """One spelling: digits, Arabic letter variants, no diacritics, lower case."""
    t = unicodedata.normalize("NFKC", text).translate(_DIGITS).lower()
    t = re.sub(r"[\u064B-\u0652\u0640]", "", t)
    for a, b in (("أ", "ا"), ("إ", "ا"), ("آ", "ا"), ("ى", "ي"), ("ة", "ه"), ("’", "'"), ("،", " , "), ("؟", "?")):
        t = t.replace(a, b)
    t = re.sub(r"\b([ap])\.m\.?", r"\1m", t)
    t = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", t)  # 8,000 steps
    return " ".join(t.split())


_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "تلات": 3, "اربع": 4, "خمس": 5, "ست": 6, "سبع": 7, "تمن": 8, "تسع": 9, "عشر": 10, "عشره": 10, "ربع": None,
}  # fmt: skip


def _numbers(t: str) -> str:
    for word, n in _WORDS.items():
        if n is not None:
            unit = r"(?=\s+(?:hours?|hrs?|minutes?|mins?|ساعات|دقايق|دقائق|دقيقه))"
            t = re.sub(rf"{B}{word}{E}{unit}", str(n), t)
    return t


def _num(text: str) -> Decimal | None:
    try:
        return Decimal(text.replace(",", "."))
    except InvalidOperation:
        return None


_NOT_A_RECORD = re.compile(
    r"\?|"
    rf"{B}(?:didn't|did not|don't|do not|haven't|couldn't|can't|cannot|never|no|not|want|wanna|will|going to|plan|"
    rf"should|would|could|if|goal|target|tomorrow|last (?:week|month|year)|ago|used to|every|"
    rf"usually|"
    rf"ما\w+ش|مش|عايز|عاوز|عايزه|عاوزه|نفسي|هدفي|هدف|بكره|لو|كان|كل يوم|عاده|الاسبوع اللي فات|الشهر اللي فات|"
    rf"مشيتش|نمتش){E}"
)
_WHY_NOT = {
    "en": "I only add things that already happened today or yesterday, said plainly. Try “I slept 6 hours”.",
    "ar": "بسجل بس اللي حصل النهارده أو امبارح، بجملة واضحة. جرب «نمت ٦ ساعات».",
}
_UNCLEAR = {
    "en": "I did not understand that. Try “my weight is 69”, “I slept 6 hours” or “walked 30 minutes”.",
    "ar": "مفهمتش. جرب «وزني ٦٩» أو «نمت ٦ ساعات» أو «مشيت ٣٠ دقيقة».",
}

_YESTERDAY = re.compile(rf"{B}(?:yesterday|امبارح|مبارح){E}")
_WEIGHT = re.compile(
    rf"{B}(?:i weigh|(?:my )?weight(?: is| was|:)?(?: now| today)?|وزني|الوزن)\s*(?:النهارده|دلوقتي|بقي|=|:)?\s*{N}\s*"
    rf"(kg|kgs|kilos?|kilograms?|lbs?|pounds?|كيلو|ك)?{E}"
)
_STEPS = re.compile(rf"{N}\s*(k)?\s*(?:steps|خطوه|خطوات){E}")
_STRESS = re.compile(
    rf"{B}(?:(?:my )?stress(?: level)?(?: is| was|:)?|التوتر|توتري|الضغط العصبي)\s*{N}"
    rf"(?:\s*(?:/|of|out of|من)\s*(\d+))?{E}"
)
_ENERGY = re.compile(
    rf"{B}(?:(?:my )?energy(?: level)?(?: is| was|:)?|طاقتي|الطاقه)\s*{N}"
    rf"(?:\s*(?:/|of|out of|من)\s*(\d+))?{E}"
)
_SLEEP = re.compile(rf"{B}(?:slept|sleep|asleep|نمت|نومي|النوم){E}")
_MOVED: tuple[tuple[str, str], ...] = (
    (r"walked briskly|brisk walk(?:ed)?|مشيت بسرعه", "walking_brisk"),
    (r"walked slowly|slow walk|strolled|مشيت براحه", "walking_slow"),
    (r"walked|walk|walking|مشيت|مشي", "walking"),
    (r"jogged|jogging|jog|هرولت", "jogging"),
    (r"ran|run|running|جريت|جري", "running"),
    (r"cycled|cycling|biked|bike ride|bike|عجله|عجل", "cycling"),
    (r"swam|swimming|swim|سباحه|عومت|سبحت", "swimming"),
    (r"weight training|lifted weights|weights|حديد|اوزان", "weights"),
    (r"yoga|يوجا", "yoga"),
    (r"aerobics|ايروبكس", "aerobics"),
    (r"football|soccer|كوره", "football"),
    (r"basketball|باسكت|سله", "basketball"),
    (r"tennis|تنس", "tennis"),
    (r"gym|worked out|workout|جيم|اتمرنت|تمرين", "gym"),
)
_HINTS: tuple[tuple[str, Hint], ...] = (
    (rf"{B}(?:allergic|allergy|حساسيه){E}", "allergy"),
    (rf"{B}(?:i took|medicine|pill|tablet|اخدت|دوا|حبايه){E}", "medicine"),
    (rf"{B}(?:i ate|i had|ate|breakfast|lunch|dinner|اكلت|فطرت|اتغديت|اتعشيت){E}", "meal"),
)


def duration_minutes(t: str) -> int | None:
    """ "6 hours", "6 hours 30 minutes", "6.5 h", "half an hour", "ساعه ونص", "ساعتين", "٦ ساعات ونص", "نص ساعه"."""
    t = _numbers(t)
    total = Decimal(0)
    found = False
    for pattern, minutes in (
        (rf"{B}(?:half an hour|half hour|نص ساعه){E}", 30),
        (rf"{B}(?:quarter of an hour|ربع ساعه){E}", 15),
        (rf"{B}تلت ساعه{E}", 20),
    ):
        if re.search(pattern, t):
            return minutes
    m = re.search(rf"{N}\s*(?:hours?|hrs?|h|ساعات|ساعه){E}", t)
    if m:
        total, found = total + (_num(m.group(1)) or Decimal(0)) * 60, True
    elif re.search(rf"{B}ساعتين{E}", t):
        total, found = total + 120, True
    elif re.search(rf"{B}(?:an hour|ساعه){E}", t):
        total, found = total + 60, True
    if found:
        if re.search(rf"{B}(?:and a half|ونص){E}", t):
            total += 30
        elif re.search(rf"{B}(?:and a quarter|وربع){E}", t):
            total += 15
    m = re.search(rf"(?:و\s?)?{N}\s*(?:minutes?|mins?|min|m|دقيقه|دقايق|دقائق){E}", t)
    if m:
        total, found = total + (_num(m.group(1)) or Decimal(0)), True
    return int(total) if found and total == int(total) and total > 0 else None


_PM = ("pm", "p.m.", "م", "مساء", "بليل", "بالليل")
_AM = ("am", "a.m.", "ص", "صباحا", "الصبح")
_CLOCK = r"(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.|صباحا|الصبح|مساء|بليل|بالليل|ص|م)?"
_INTERVAL = re.compile(
    rf"(?:from|between|at|من|الساعه)?\s*(?:الساعه\s*)?{_CLOCK}\s*"
    rf"(?:to|till|until|and woke(?: up)? at|and|-|–|لحد|الي|ل|لـ|وصحيت|و صحيت)\s*(?:الساعه\s*)?{_CLOCK}(?![\w.:])"
)


def _clock(hour: str, minute: str | None, mark: str | None, *, bedtime: bool) -> tuple[int, int] | None:
    h, m = int(hour), int(minute or 0)
    if h > 23 or m > 59:
        return None
    if mark in _PM and h < 12:
        h += 12
    elif mark in _AM and h == 12:
        h = 0
    elif mark is None and bedtime and 7 <= h <= 11:
        h += 12  # "slept 11 to 7": a bedtime; the proposal shows 23:00 for the user to confirm
    elif mark is None and bedtime and h == 12:
        h = 0
    return h, m


def _sleep(t: str, now: datetime, yesterday: bool) -> dict[str, Any] | None:
    woke_day = now - timedelta(days=1) if yesterday else now
    m = _INTERVAL.search(t)
    if m:
        if re.match(r"\s*(?:hours?|hrs?|h|ساعات|ساعه)", t[m.end() :]):
            return None  # "6-7 hours" is a range, not two clock times
        a = _clock(m.group(1), m.group(2), m.group(3), bedtime=True)
        b = _clock(m.group(4), m.group(5), m.group(6), bedtime=False)
        if a is None or b is None:
            return None
        end = woke_day.replace(hour=b[0], minute=b[1], second=0, microsecond=0)
        if end > now:
            return None
        start = end.replace(hour=a[0], minute=a[1])
        if start >= end:
            start -= timedelta(days=1)
        return {"record_type": "sleep", "start": start, "end": end}
    minutes = duration_minutes(t)
    if minutes is None or minutes > 1440:
        return None
    return {"record_type": "sleep", "minutes": minutes, "at": woke_day}


def _score(m: re.Match[str], kind: str, at: datetime) -> dict[str, Any] | None:
    value, scale = _num(m.group(1)), m.group(2)
    if value is None or value != int(value) or not 0 <= value <= 10 or scale not in (None, "10"):
        return None  # another scale is not converted silently
    return {"record_type": kind, "score": int(value), "at": at}


def _one(t: str, now: datetime) -> dict[str, Any] | None:
    """One clause -> one record, or None."""
    yesterday = bool(_YESTERDAY.search(t))
    at = now - timedelta(days=1) if yesterday else now
    if m := _WEIGHT.search(t):
        value = _num(m.group(1))
        if value is None:
            return None
        if (m.group(2) or "").startswith(("lb", "pound")):
            value *= LB
        value = value.quantize(Decimal("0.1"))
        return {"record_type": "weight", "weight_kg": value, "at": at} if 20 <= value <= 400 else None
    if m := _STEPS.search(t):
        steps = (_num(m.group(1)) or Decimal(0)) * (1000 if m.group(2) else 1)
        return {"record_type": "steps", "steps": int(steps), "at": at} if 0 < steps <= 200_000 else None
    if m := _STRESS.search(t):
        return _score(m, "stress", at)
    if m := _ENERGY.search(t):
        return _score(m, "energy", at)
    if _SLEEP.search(t):
        return _sleep(t, now, yesterday)
    for words, exercise in _MOVED:
        if re.search(rf"{B}(?:{words}){E}", t):
            minutes = duration_minutes(t)
            if minutes is None or minutes > 1440:
                return None
            return {
                "record_type": "exercise", "exercise": exercise, "minutes": minutes, "at": at, "time_known": False,
            }  # fmt: skip
    return None


_SPLIT = re.compile(r"\s*(?:[;.!\n](?!\d)|\s,\s|,\s)\s*|\s+(?:and|then)\s+(?=(?:i|my|walked|ran|slept|cycled|swam)\b)|"
                    r"\s+و(?=(?:مشيت|نمت|وزني|جريت|اتمرنت|لعبت|سبحت))")  # fmt: skip


def parse(text: str, now: datetime) -> Parsed:
    """`now` is the phone's clock with its offset. All or nothing: one unclear part means nothing is proposed."""
    language = language_of(text)
    out = Parsed(language)
    t = clean(text)
    if _NOT_A_RECORD.search(t):
        out.reason = _WHY_NOT[language]
        return out
    for part in (p for p in _SPLIT.split(t) if p and p.strip()):
        record = _one(part, now)
        if record is None:
            hint = next((h for pattern, h in _HINTS if re.search(pattern, t)), None)
            return Parsed(language, hint=hint, reason=None if hint else _UNCLEAR[language])
        out.records.append(record)
    if not out.records:
        out.reason = _UNCLEAR[language]
    return out
