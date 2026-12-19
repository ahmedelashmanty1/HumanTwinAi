"""Understand free wording (INC-05): fixed rules first, then a language model for what the rules cannot read.

The model only *reads*. It returns a small form (which kind of record, which numbers, which day). Fixed code then checks
that every number, name and clock time is in the user's own sentence, converts units, and builds the proposal. A value
that is not in the sentence is refused, so the model cannot invent one. Nothing is saved until the user agrees, and
nothing here reaches a safety check.

Privacy (CI04): only the sentence is sent, with no name, id or profile field. Neither it nor the reply is logged.
"""

import json
import logging
import re
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx

from app.assistant.quick_add import LB, Hint, Parsed, clean, days_back, language_of, night, number_words, parse
from app.core.config import Settings, get_settings
from app.records.met import get_activities

log = logging.getLogger("humantwin.assistant")

KINDS = ("weight", "steps", "exercise", "sleep", "stress", "energy", "symptom")
TOPICS = ("records", "meal", "allergy", "medicine", "not_happened", "someone_else", "other")
DAYS = ("today", "yesterday", "day_before_yesterday", "monday", "tuesday", "wednesday", "thursday", "friday",
        "saturday", "sunday", "other")  # fmt: skip
MILE = Decimal("1.609344")  # exact by definition
KM = {"km": Decimal(1), "m": Decimal("0.001"), "mile": MILE}


def _form() -> dict[str, Any]:
    def maybe(kind: str) -> dict[str, Any]:
        return {"type": [kind, "null"]}

    def choice(*options: str) -> dict[str, Any]:
        return {"type": ["string", "null"], "enum": [*options, None]}

    record = {
        "kind": {"type": "string", "enum": list(KINDS)},
        "day": {"type": "string", "enum": list(DAYS)},
        "exercise": choice(*get_activities(), "other"),
        "name": maybe("string"),
        "hours": maybe("number"),
        "minutes": maybe("number"),
        "distance": maybe("number"),
        "distance_unit": choice(*KM),
        "start": maybe("string"),
        "end": maybe("string"),
        "value": maybe("number"),
        "unit": choice("kg", "lb", "steps", "of_10", "other"),
    }
    return {
        "type": "object",
        "properties": {
            "topic": {"type": "string", "enum": list(TOPICS)},
            "records": {
                "type": "array",
                "maxItems": 6,
                "items": {
                    "type": "object", "properties": record, "required": list(record), "additionalProperties": False,
                },
            },
        },
        "required": ["topic", "records"],
        "additionalProperties": False,
    }  # fmt: skip


def _system() -> str:
    keys = ", ".join(f"{a.key} ({a.label})" for a in get_activities().values())
    return f"""You read one short message a person typed into a health diary, in English, Egyptian Arabic, Arabic in \
Latin letters, or a mix, possibly with typos. Fill the form. You only copy what the message says. Never calculate, \
guess or add a number: use null for anything not said.

topic:
- records: the writer says something about their own body or activity that already happened or is true now.
- meal: they ate or drank something. allergy: they have an allergy. medicine: they took a medicine.
- not_happened: a wish, goal, plan, advice, question, or something they did not do or did not finish.
- someone_else: it is about another person. other: anything else.
Give records only for the topic "records", or when a meal, allergy or medicine is mentioned beside them.

Each record:
- kind: weight | steps | exercise | sleep | stress | energy | symptom. Use one record for each thing that happened. A \
distance or duration of walking is an exercise, a count of steps is steps. A pain or complaint is a symptom.
- day: the day it happened, "today" if not said. For last night's sleep use today. امبارح is yesterday, اول امبارح is \
day_before_yesterday. Use "other" only if the message names a day older than a week.
- exercise: one of {keys}; or other, with the activity in name. A plain walk is walking; use \
walking_slow or walking_brisk only if the message says slow or fast. Taking the dog out is walking. Null for \
other kinds.
- name: for a symptom or an "other" exercise, the words copied from the message, in its language. Otherwise null.
- hours, minutes: how long, exactly as said. "an hour and a half" / "ساعة ونص" is hours 1, minutes 30. "ساعة الا ربع" \
is hours null, minutes 45. "٣ ساعات الا ربع" is hours 2, minutes 45. "نص ساعة" is minutes 30. "ساعتين" is hours 2.
- distance, distance_unit: km, m or mile. For walking, running or cycling, "5k", "5 kilo" and "٥ كيلو" mean 5 km.
- start, end: clock times as HH:MM in 24 hours, only when the message gives both. For sleep, start is falling asleep \
and end is waking up: "11 to 7" is 23:00 and 07:00, and midnight is 00:00. Then leave hours and minutes null.
- value, unit: body weight in kg or lb, a number of steps, or a 0 to 10 score for stress or energy (of_10). Use unit \
other for any other scale. "stressed" or "tired" without a number has value null.
"Barely slept, maybe 4 hours" and "مانمتش غير ٤ ساعات" mean 4 hours of sleep did happen."""


async def _chat(s: Settings, text: str) -> str:
    """One question to the configured model. Raises on any failure."""
    messages = [{"role": "system", "content": _system()}, {"role": "user", "content": text}]
    async with httpx.AsyncClient(timeout=s.assistant_timeout_s) as http:
        if s.llm_provider == "groq":
            r = await http.post(
                f"{s.groq_base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {s.llm_api_key or s.groq_api_key}"},
                json={
                    "model": s.llm_model or s.groq_model, "temperature": 0, "max_completion_tokens": 700,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        messages[0] | {"content": _system() + "\nReply with only JSON that fits this schema: "
                                       + json.dumps(_form())},
                        messages[1],
                    ],
                },
            )  # fmt: skip
            r.raise_for_status()
            return str(r.json()["choices"][0]["message"]["content"])
        r = await http.post(
            f"{(s.ollama_url or 'http://localhost:11434').rstrip('/')}/api/chat",
            json={
                "model": s.llm_model or s.ollama_model, "messages": messages, "stream": False, "format": _form(),
                "think": False, "keep_alive": "30m", "options": {"temperature": 0, "num_predict": 700},
            },
        )  # fmt: skip
        r.raise_for_status()
        return str(r.json()["message"]["content"])


def model_ready(s: Settings) -> bool:
    if not s.llm_enabled:
        return False
    return s.llm_provider == "ollama" or (s.llm_provider == "groq" and bool(s.llm_api_key or s.groq_api_key))


# ---- checking the form against the sentence -------------------------------------------------------------------------


class NotInText(ValueError):
    """The model gave something the sentence does not say."""


class Missing(ValueError):
    """The sentence is clear but leaves out what the record needs."""


class Said:
    """The numbers a sentence really contains, in digits or words, and what they can add up to."""

    def __init__(self, text: str) -> None:
        self.days_back, rest = days_back(clean(text))
        self.text = number_words(rest)
        t = self.text
        self.numbers = {Decimal(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", t)}
        self.numbers |= {Decimal(n) * 1000 for n in re.findall(r"(\d+(?:\.\d+)?)\s*(?:k\b|thousand|الاف|الف)", t)}
        if re.search(r"\ban? (?:hour|mile|kilomet)|\bhour\b|ساعه|\bsa3a\b|\bميل\b", t):
            self.numbers.add(Decimal(1))
        if re.search(r"ساعتين|\bsa3teen\b|\bcouple\b", t):
            self.numbers.add(Decimal(2))
        minus = re.search(r"الا (?:ربع|تلت)|quarter to", t)
        self.parts = {Decimal(0)}  # the minutes a spoken fraction stands for
        if re.search(r"\bhalf\b|نص|\bnos\b", t):
            self.parts.add(Decimal(30))
        if re.search(r"\bquarter\b|ربع|\brob3\b", t):
            self.parts |= {Decimal(-15), Decimal(45)} if minus else {Decimal(15), Decimal(45)}
        if re.search(r"تلت|\bthird\b", t):
            self.parts |= {Decimal(-20), Decimal(40)} if minus else {Decimal(20)}

    def amount(self, value: Any) -> Decimal:
        v = Decimal(str(value))
        halves = {n + p / 60 for n in self.numbers | {Decimal(0)} for p in self.parts}
        if v not in self.numbers and v not in halves:
            raise NotInText
        return v

    def minutes(self, hours: Any, minutes: Any) -> int | None:
        if hours is None and minutes is None:
            return None
        total = Decimal(str(hours or 0)) * 60 + Decimal(str(minutes or 0))
        n, p = self.numbers, self.parts
        said = {a + b for a in n | {Decimal(0)} for b in p} | {a * 60 + b for a in n for b in p}
        said |= {a * 60 + b for a in n for b in n if b < 60}
        if total <= 0 or total not in said or total != int(total):
            raise NotInText
        return int(total)

    def clock(self, value: Any) -> tuple[int, int]:
        m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(value))
        if not m or int(m[1]) > 23 or int(m[2]) > 59:
            raise NotInText
        hour, minute = int(m[1]), int(m[2])
        past = {Decimal(0)} | self.numbers | self.parts
        twelve = {int(n) % 12 for n in self.numbers if n <= 24 and n == int(n)}
        if re.search(r"midnight|noon|نص الليل|منتصف الليل", self.text):
            twelve.add(0)
        before = {int(60 + p) for p in self.parts if p < 0}  # "quarter to 8" is 7:45
        if not ((hour % 12 in twelve and Decimal(minute) in past) or ((hour + 1) % 12 in twelve and minute in before)):
            raise NotInText
        return hour, minute

    def words(self, name: Any) -> str:
        """The name in the user's own words: each word must be in the sentence."""
        out = " ".join(str(name or "").split())[:100]
        if not out or not all(w in self.text for w in clean(out).split()):
            raise NotInText
        return out


def _day(name: str, now: datetime, said: Said) -> datetime:
    if said.days_back:  # counted by the rules, not by the model
        back = said.days_back
        if back > 7:
            raise Missing("day")
        return now - timedelta(days=back)
    known = {"today": 0, "yesterday": 1, "day_before_yesterday": 2}
    back = known.get(name, -1)
    if back < 0:
        if name not in DAYS[3:10]:
            raise Missing("day")
        back = (now.weekday() - DAYS[3:10].index(name)) % 7 or 7  # "on Friday" is the last one before today
    return now - timedelta(days=back)


def _record(r: dict[str, Any], said: Said, now: datetime) -> dict[str, Any]:
    kind, at = r["kind"], _day(r["day"], now, said)
    if kind in ("exercise", "sleep"):
        minutes = said.minutes(r["hours"], r["minutes"])
        start = end = None
        if minutes is None and r["start"] and r["end"]:
            (h1, m1), (h2, m2) = said.clock(r["start"]), said.clock(r["end"])
            if kind == "sleep" and h1 == 12 and h2 < 12:
                h1 = 0  # asleep at 12:30 and awake at 7: after midnight, not noon
            nap = re.search(r"\bnap|afternoon|الضهر|العصر|قيلوله", said.text)
            if kind == "sleep" and nap and 1 <= h1 < h2 <= 8:
                h1, h2 = h1 + 12, h2 + 12  # a nap "from 2 to 4" is in the afternoon
            start, end = night(at, (h1, m1), (h2, m2), now)
            if end > now:
                raise Missing("future")
        if kind == "sleep":
            if start and end:
                if end - start > timedelta(hours=16):
                    raise NotInText
                return {"record_type": "sleep", "start": start, "end": end}
            if minutes is None:
                raise Missing("sleep")
            return {"record_type": "sleep", "minutes": minutes, "at": at}
        km = None
        if r["distance"] is not None:
            km = (said.amount(r["distance"]) * KM[r["distance_unit"] or "km"]).quantize(Decimal("0.001"))
        if minutes is None and km is None and start is None:
            raise Missing("exercise")
        if r["exercise"] is None:
            raise NotInText
        paced = re.search(r"brisk|fast|quick|slow|stroll|سرع|سريع|براح|راحه|بطي|bsor3a|bra7a", said.text)
        exercise = r["exercise"]
        if exercise in ("walking_slow", "walking_brisk") and not paced:
            exercise = "walking"  # the sentence says nothing about the pace
        out = {"record_type": "exercise", "exercise": exercise, "at": at, "time_known": False}
        if r["exercise"] == "other":
            out["name"] = said.words(r["name"])
        if start and end:
            out |= {"at": start, "time_known": True, "minutes": int((end - start).total_seconds() // 60)}
        elif minutes is not None:
            out["minutes"] = minutes
        if km is not None:
            out["distance_km"] = km
        return out
    if kind == "symptom":
        return {"record_type": "symptom", "name": said.words(r["name"]), "at": at}
    if r["value"] is None:
        raise Missing(kind)
    value = said.amount(r["value"])
    if kind == "weight":
        if r["unit"] not in ("kg", "lb", None):
            raise NotInText
        kg = (value * LB if r["unit"] == "lb" else value).quantize(Decimal("0.1"))
        if not 20 <= kg <= 400:
            raise Missing("weight")
        return {"record_type": "weight", "weight_kg": kg, "at": at}
    if value != int(value):
        raise NotInText
    if kind == "steps":
        return {"record_type": "steps", "steps": int(value), "at": at}
    if r["unit"] not in ("of_10", None) or not 0 <= value <= 10:
        raise Missing(kind)  # another scale is not converted silently
    return {"record_type": kind, "score": int(value), "at": at}


ASK = {
    "sleep": ("How long did you sleep? For example, add “7 hours” or “from 11 to 7”.",
              "نمت قد إيه؟ اكتب مثلا «٧ ساعات» أو «من ١١ لـ ٧»."),
    "exercise": ("How long or how far? For example, add “30 minutes” or “5 km”.",
                 "قد إيه؟ اكتب مثلا «٣٠ دقيقة» أو «٥ كيلو»."),
    "stress": ("How stressed, from 0 to 10? For example, “stress 7”.", "التوتر كام من ١٠؟ مثلا «التوتر ٧»."),
    "energy": ("How much energy, from 0 to 10? For example, “energy 4”.", "طاقتك كام من ١٠؟ مثلا «طاقتي ٤»."),
    "weight": ("What was the weight? For example, “69 kg”.", "الوزن كام؟ مثلا «٦٩ كيلو»."),
    "steps": ("How many steps? For example, “8000 steps”.", "كام خطوة؟ مثلا «٨٠٠٠ خطوة»."),
    "day": ("Which day was it? For an older day, use the form.", "كان يوم إيه؟ لو يوم أقدم، استخدم النموذج."),
    "future": ("That time has not come yet today. Check the times.", "الوقت ده لسه مجاش النهارده. راجع المواعيد."),
}  # fmt: skip
NOT_YET = ("I only add things that already happened to you, so I added nothing.",
           "بسجل بس اللي حصل لك فعلا، فمضفتش حاجة.")  # fmt: skip
UNSURE = ("I am not sure what to record. Say what you did and how much, or use the form.",
          "مش متأكد أسجل إيه. قول عملت إيه وقد إيه، أو استخدم النموذج.")  # fmt: skip


def build(form: dict[str, Any], text: str, now: datetime) -> Parsed:
    """The model's form -> a proposal, after every value is found in the sentence. All or nothing."""
    out = Parsed(language_of(text), read_by="model")
    arabic = out.language == "ar"
    topic, said = form.get("topic"), Said(text)
    hint: Hint | None = topic if topic in ("meal", "allergy", "medicine") else None
    out.hint = hint
    if topic in ("not_happened", "someone_else"):
        out.reason = NOT_YET[arabic]
        return out
    try:
        records = [_record(r, said, now) for r in form.get("records") or []]
    except Missing as m:
        out.reason = None if hint else ASK[str(m)][arabic]
        return out
    except (NotInText, KeyError, TypeError, ValueError, ArithmeticError):
        out.reason = None if hint else UNSURE[arabic]
        return out
    out.records = records
    if not records and hint is None:
        out.reason = UNSURE[arabic]
    return out


async def understand(text: str, now: datetime) -> Parsed:
    """Rules when they read the whole sentence, otherwise the model. Without a model, the rules' answer stands."""
    found = parse(text, now)
    s = get_settings()
    if found.sure or not model_ready(s):
        if not found.sure:
            found.records = []  # the rules saw a record but not the whole sentence
            found.reason = found.reason or (None if found.hint else UNSURE[found.language == "ar"])
        return found
    try:
        form = json.loads(await _chat(s, text))
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as exc:
        log.warning("assistant model unavailable", extra={"event": "assistant_model_failed", "why": type(exc).__name__})
        found.records = []
        found.reason = found.reason or (None if found.hint else UNSURE[found.language == "ar"])
        return found
    return build(form if isinstance(form, dict) else {}, text, now)
