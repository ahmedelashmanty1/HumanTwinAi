"""Quick add (INC-05 groundwork for the assistant): one short sentence in English or Egyptian Arabic -> daily records.

Fixed rules only; app/assistant/understand.py adds a language model for wording they cannot read.
Ported and extended from the legacy demo's chat.py, which did not parse a sleep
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
    read_by: Literal["rules", "model"] = "rules"
    sure: bool = True  # False: the rules did not account for the whole sentence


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
    "تلات": 3, "اربع": 4, "خمس": 5, "ست": 6, "سبع": 7, "تمن": 8, "تسع": 9, "عشر": 10, "عشره": 10,
    "تلاته": 3, "اربعه": 4, "خمسه": 5, "سته": 6, "سبعه": 7, "تمانيه": 8, "تسعه": 9, "عشرين": 20, "تلاتين": 30,
    "thirteen": 13, "fourteen": 14, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "seventy": 70,
    "eighty": 80, "ninety": 90, "حداشر": 11, "اتناشر": 12, "تلتاشر": 13, "اربعتاشر": 14, "خمستاشر": 15, "ستاشر": 16,
    "سبعتاشر": 17, "تمنتاشر": 18, "تسعتاشر": 19, "اربعين": 40, "خمسين": 50, "ستين": 60, "سبعين": 70, "تمانين": 80,
    "تسعين": 90,
}  # fmt: skip


_TENS = "|".join(w for w, n in _WORDS.items() if n and n >= 20)
_ONES = "|".join(w for w, n in _WORDS.items() if n and n < 10 and w.isascii())
_AR_TENS = "|".join(w for w, n in _WORDS.items() if n >= 20 and not w.isascii())
_AR_ONES = "واحد|اتنين|" + "|".join(w for w, n in _WORDS.items() if n < 10 and not w.isascii())
_BEFORE_UNIT = (
    r"(?=\s+(?:hours?|hrs?|minutes?|mins?|km|kms|kilomet(?:er|re)s?|miles?|thousand|steps|"
    r"days|ايام|ساعات|دقايق|دقائق|دقيقه|كيلو|كيلومتر|الاف|خطوات))"
)


def _numbers(t: str) -> str:
    """Number words in front of a unit, as digits."""
    t = re.sub(rf"{B}({_TENS})[ -]({_ONES}){E}", lambda m: str((_WORDS[m[1]] or 0) + (_WORDS[m[2]] or 0)), t)
    few = {"واحد": 1, "اتنين": 2} | _WORDS
    t = re.sub(rf"{B}({_AR_ONES}) و ?({_AR_TENS}){E}", lambda m: str(few[m[1]] + few[m[2]]), t)  # خمسة وعشرين
    for word, n in _WORDS.items():
        if n is not None:
            t = re.sub(rf"{B}{word}{E}{_BEFORE_UNIT}", str(n), t)
    t = re.sub(rf"{B}عشر ?ت?الاف{E}|{B}عشرتلاف{E}", "10000", t)
    return re.sub(rf"{N}\s*(?:thousand|الاف){E}", lambda m: str(int(float(m[1]) * 1000)), t)


_AMOUNT = r"km|kms|kg|kgs|kilos?|kilomet(?:er|re)s?|kilograms?|miles?|lbs?|pounds?|كيلو|كيلومتر|كم|ميل"
_PART = r"(نص|ربع|half|quarter)"
_HALF = {"نص": ".5", "half": ".5", "ربع": ".25", "quarter": ".25"}


def _fractions(t: str) -> str:
    """ "3 كيلو ونص", "5 and a half km", "وزني 69 ونص" -> 3.5, 5.5 and 69.5 written as digits."""
    t = re.sub(
        rf"{B}(\d+) ({_AMOUNT}) (?:و ?|and (?:a )?){_PART}{E}(?! (?:ساعه|an? hour|hour))",
        lambda m: f"{m[1]}{_HALF[m[3]]} {m[2]}", t,
    )  # fmt: skip
    t = re.sub(rf"{B}(\d+) (?:و ?|and (?:a )?){_PART} (?={_AMOUNT}|hours?{E})", lambda m: f"{m[1]}{_HALF[m[2]]} ", t)
    return re.sub(rf"{B}((?:وزني|الوزن|weight|weigh)[^\d]{{0,12}}\d+) (?:و ?|and (?:a )?){_PART}{E}",
                  lambda m: f"{m[1]}{_HALF[m[2]]}", t)  # fmt: skip


def _clock_fractions(t: str) -> str:
    """ "6 ونص", "half past 6", "7 الا ربع" -> 6:30 and 6:45, for clock times."""
    past = {"نص": 30, "half": 30, "ربع": 15, "quarter": 15, "تلت": 20}
    t = re.sub(rf"{B}(half|quarter) past (\d{{1,2}}){E}", lambda m: f"{m[2]}:{past[m[1]]}", t)
    t = re.sub(rf"{B}(\d{{1,2}}) و ?(نص|ربع|تلت){E}", lambda m: f"{m[1]}:{past[m[2]]}", t)

    def before(hour: str, part: str) -> str:
        return f"{int(hour) - 1 or 12}:{60 - past[part]}"

    t = re.sub(rf"{B}quarter to (\d{{1,2}}){E}", lambda m: before(m[1], "quarter"), t)
    return re.sub(rf"{B}(\d{{1,2}}) الا (ربع|تلت){E}", lambda m: before(m[1], m[2]), t)


def number_words(t: str) -> str:
    """Every number word as digits, wherever it stands (for checking a model's answer against the sentence)."""
    t = _numbers(t)
    for word, n in _WORDS.items():
        if n is not None:
            t = re.sub(rf"{B}{word}{E}", str(n), t)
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

# The sentence starts with another person, or says that it did not happen: never a record, whatever a model answers
_OTHERS = (
    r"my (?:\w+ )?(?:brother|sister|mom|mum|dad|mother|father|wife|husband|son|daughter|friend|kid|baby)|he|she|they|"
    r"اخويا|اخوي|اختي|ابويا|بابا|امي|ماما|مراتي|جوزي|ابني|بنتي|صاحبي|صاحبتي|هو|هي"
)
NOT_MINE = re.compile(rf"^(?:and |و)?(?:{_OTHERS})(?:'s)?{E}")
NOT_DONE = re.compile(
    rf"{B}(?:almost|nearly|gave up|was going to|was about to|remind me|need to|have to|must|"
    rf"كنت ه\w+|كنت ح\w+|كان نفسي|لازم|المفروض|كنت عايز|كنت عاوز){E}"
)
# Wording that changes what a sentence means, or a second amount: the rules must not answer alone
_DOUBT = re.compile(
    rf"{B}(?:almost|nearly|but|gave up|tried|he|she|they|his|her|my (?:brother|sister|mom|mum|dad|mother|father|wife|"
    rf"husband|son|daughter|friend)|twice|times|each|another|less|minus|مرتين|مرات|كل|day before|"
    rf"monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    rf"بس|كنت|"
    rf"السبت|الحد|الاتنين|التلات|الاربع|الخميس|الجمعه){E}"
)
_YESTERDAY = re.compile(rf"{B}(?:yesterday|امبارح|مبارح){E}")
_WEIGHT = re.compile(
    rf"{B}(?:i weigh|(?:my )?weight(?: is| was|:)?(?: now| today)?|وزني|الوزن)\s*(?:النهارده|دلوقتي|بقي|=|:)?\s*{N}\s*"
    rf"(kg|kgs|kilos?|kilograms?|lbs?|pounds?|كيلو|ك)?{E}"
)
_WEIGHT_UNIT = re.compile(  # "I'm 69 kilos": without "weight", the unit must be there
    rf"{B}(?:i'm|im|i am|weighed myself|(?:the )?scales? (?:said|says)|انا|بقيت|الميزان(?: قال)?)"
    rf"(?: now| دلوقتي)?[\s,:]*{N}\s*"
    rf"(kg|kgs|kilos?|kilograms?|lbs?|pounds?|كيلو){E}"
)
_DISTANCE = re.compile(
    rf"{N}\s*-?\s*(km|kms|k|kilos?|kilomet(?:er|re)s?|miles?|m|met(?:er|re)s?|كيلو|كيلومتر|كم|متر|ميل){E}"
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
_SLEEP = re.compile(rf"{B}(?:slept|sleep|asleep|went to bed|in bed|نمت|نومي|النوم){E}")
_MOVED: tuple[tuple[str, str], ...] = (
    (r"walked briskly|brisk walk(?:ed)?|مشيت بسرعه", "walking_brisk"),
    (r"walked slowly|slow walk|strolled|مشيت براحه", "walking_slow"),
    (r"walked|walk|walking|مشيت|مشي|اتمشيت|تمشيه", "walking"),
    (r"jogged|jogging|jog|هرولت", "jogging"),
    (r"ran|run|running|جريت|جري", "running"),
    (r"cycled|cycling|biked|bike ride|bike|عجله|عجل", "cycling"),
    (r"swam|swimming|swim|سباحه|عومت|عمت|سبحت", "swimming"),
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
    less = re.search(rf"{B}الا (ربع|تلت){E}", t)  # "ساعه الا ربع" is 45 minutes
    if found and less:
        total -= 15 if less[1] == "ربع" else 20
    elif found:
        if re.search(rf"{B}(?:and a half|ونص){E}", t):
            total += 30
        elif re.search(rf"{B}(?:and a quarter|وربع){E}", t):
            total += 15
    m = re.search(rf"(?:و\s?)?{N}\s*(?:minutes?|mins?|min|دقيقه|دقايق|دقائق){E}", t) or re.search(
        rf"h(?:ours?|rs?)? {N} ?m{E}", t
    )
    if m:
        total, found = total + (_num(m.group(1)) or Decimal(0)), True
    return int(total) if found and total == int(total) and total > 0 else None


_PM = ("pm", "p.m.", "م", "مساء")
_NIGHT = ("بليل", "بالليل")  # "12 بليل" is midnight and "2 بليل" is 2 am, but "10 بليل" is 10 pm
_AM = ("am", "a.m.", "ص", "صباحا", "الصبح")
_CLOCK = r"(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.|صباحا|الصبح|مساء|بليل|بالليل|ص|م)?"
_INTERVAL = re.compile(
    rf"(?:from|between|at|من|الساعه)?\s*(?:الساعه\s*)?{_CLOCK}\s*"
    rf"(?:to|till?|until|and woke(?: up)? at|and got up at|and|-|–|لحد|الي|ل|لـ|وصحيت|و صحيت)"
    rf"\s*(?:الساعه\s*)?{_CLOCK}(?![\w.:])"
)


def _clock(hour: str, minute: str | None, mark: str | None, *, bedtime: bool) -> tuple[int, int] | None:
    h, m = int(hour), int(minute or 0)
    if h > 23 or m > 59:
        return None
    if mark in _NIGHT and h <= 12:
        h = h % 12 if h == 12 or h < 6 else h + 12
    elif mark in _PM and h < 12:
        h += 12
    elif mark in _AM and h == 12:
        h = 0
    elif mark is None and bedtime and 7 <= h <= 11:
        h += 12  # "slept 11 to 7": a bedtime; the proposal shows 23:00 for the user to confirm
    elif mark is None and bedtime and h == 12:
        h = 0
    return h, m


def night(day: datetime, start: tuple[int, int], end: tuple[int, int], now: datetime) -> tuple[datetime, datetime]:
    """A sleep on a named day. "Yesterday from 11 pm to 7" began yesterday and ended today."""
    woke = day.replace(hour=end[0], minute=end[1], second=0, microsecond=0)
    if day.date() < now.date() and start[0] >= 18 and start > end and woke + timedelta(days=1) <= now:
        woke += timedelta(days=1)
    slept = woke.replace(hour=start[0], minute=start[1])
    return (slept if slept < woke else slept - timedelta(days=1)), woke


def _sleep(t: str, day: datetime, now: datetime) -> dict[str, Any] | None:
    clocks = _clock_fractions(t)
    m = _INTERVAL.search(clocks)
    if m:
        if re.match(r"\s*(?:hours?|hrs?|h|ساعات|ساعه)", clocks[m.end() :]):
            return None  # "6-7 hours" is a range, not two clock times
        a = _clock(m.group(1), m.group(2), m.group(3), bedtime=True)
        b = _clock(m.group(4), m.group(5), m.group(6), bedtime=False)
        if a is None or b is None:
            return None
        start, end = night(day, a, b, now)
        return {"record_type": "sleep", "start": start, "end": end} if end <= now else None
    minutes = duration_minutes(t)
    if minutes is None or minutes > 1440:
        return None
    return {"record_type": "sleep", "minutes": minutes, "at": day}


def _score(m: re.Match[str], kind: str, at: datetime) -> dict[str, Any] | None:
    value, scale = _num(m.group(1)), m.group(2)
    if value is None or value != int(value) or not 0 <= value <= 10 or scale not in (None, "10"):
        return None  # another scale is not converted silently
    return {"record_type": kind, "score": int(value), "at": at}


_BACK = re.compile(
    rf"{B}(?:(\d) days? ago|من (\d) (?:ايام|يوم)|(two days ago|a couple of days ago|(?:the )?day before yesterday|"
    rf"من يومين|اول امبارح|اول مبارح)){E}"
)


def days_back(t: str) -> tuple[int, str]:
    """ "3 days ago", "اول امبارح" -> how many days, and the sentence without those words. 0 when nothing is said."""
    m = _BACK.search(t)
    if m is None:
        return 0, t
    return (2 if m[3] else int(m[1] or m[2])), " ".join((t[: m.start()] + " " + t[m.end() :]).split())


def _distance(t: str) -> Decimal | None:
    if re.search(rf"{B}(?:نص كيلو|half a (?:km|kilomet(?:er|re))){E}", t):
        return Decimal("0.5")
    m = _DISTANCE.search(_numbers(t))
    if m is None or (value := _num(m.group(1))) is None:
        return None
    unit = m.group(2)
    if unit in ("mile", "miles", "ميل"):
        value *= Decimal("1.609344")
    elif unit in ("m", "متر") or unit.startswith("met"):
        value /= 1000
    return value.quantize(Decimal("0.001")) if 0 < value <= 500 else None


def _used(r: dict[str, Any]) -> int:
    """How many numbers of the sentence a record can account for."""
    if "start" in r:
        return sum(2 if r[k].minute else 1 for k in ("start", "end"))
    return sum(k in r for k in ("minutes", "distance_km")) + (r["record_type"] in ("weight", "steps"))


def _parts(r: dict[str, Any]) -> int:
    """How many spoken fractions ("ونص", "half") a record can account for."""
    amounts = (r.get("distance_km"), r.get("weight_kg"))
    clocks = [r[k].minute for k in ("start", "end") if k in r]
    return sum(bool(x) for x in [r.get("minutes", 0) % 60, *clocks, *(a is not None and a % 1 != 0 for a in amounts)])


def _one(t: str, day: datetime, now: datetime) -> dict[str, Any] | None:
    """One clause -> one record, or None. `day` is the day it speaks of, `now` the phone's clock."""
    at = day - timedelta(days=1) if _YESTERDAY.search(t) else day
    if m := _WEIGHT.search(t) or _WEIGHT_UNIT.search(t):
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
        return _sleep(t, at, now)
    for words, exercise in _MOVED:
        if re.search(rf"{B}(?:{words}){E}", t):
            minutes, km = duration_minutes(t), _distance(t)
            if (minutes is None and km is None) or (minutes or 0) > 1440:
                return None
            record = {"record_type": "exercise", "exercise": exercise, "at": at, "time_known": False}
            return record | ({"minutes": minutes} if minutes else {}) | ({"distance_km": km} if km else {})
    return None


_SPLIT = re.compile(r"\s*(?:[;.!\n](?!\d)|\s,\s|,\s)\s*|\s+(?:and|then)\s+(?=(?:i|my|walked|ran|slept|cycled|swam)\b)|"
                    r"\s+و(?=(?:مشيت|نمت|وزني|جريت|اتمرنت|لعبت|سبحت))")  # fmt: skip


def parse(text: str, now: datetime) -> Parsed:
    """`now` is the phone's clock with its offset. All or nothing: one unclear part means nothing is proposed."""
    language = language_of(text)
    out = Parsed(language)
    back, t = days_back(_numbers(clean(text)))
    whole, t = t, _fractions(t)
    day = now - timedelta(days=back) if back <= 7 else now
    if NOT_MINE.search(t) or NOT_DONE.search(t):
        out.reason = _WHY_NOT[language]
        return out
    if _NOT_A_RECORD.search(t):
        out.reason, out.sure = _WHY_NOT[language], False
        return out
    for part in (p for p in _SPLIT.split(t) if p and p.strip()):
        record = _one(part, day, now)
        if record is None:
            hint = next((h for pattern, h in _HINTS if re.search(pattern, t)), None)
            return Parsed(language, hint=hint, reason=None if hint else _UNCLEAR[language], sure=False)
        out.records.append(record)
    if not out.records:
        out.reason = _UNCLEAR[language]
    numbers = len(re.findall(r"\d+(?:[.,]\d+)?", _numbers(t).replace(":", " ")))
    scored = sum(2 if re.search(r"10", t) else 1 for r in out.records if "score" in r)
    short = re.search(rf"{B}\d{{1,2}} ?m{E}", t)  # "walked 30 m": metres or minutes?
    fractions = len(re.findall(rf"{B}و?(?:نص|ربع|تلت|half|quarter){E}", whole))
    out.sure = (
        bool(out.records) and back <= 7 and not short and not _DOUBT.search(t)
        and numbers <= sum(map(_used, out.records)) + scored
        and fractions <= sum(map(_parts, out.records))
    )  # fmt: skip
    return out
