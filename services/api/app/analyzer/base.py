"""C3.1 food recognition: the IMealAnalyzer interface, the shared prompt and the reply parser (SI01, NFR11).

A model lists the foods it can see. Its output is a set of *predictions*: nothing is a food the user ate until the user
confirms it (FR08, rule 6), and a predicted ingredient never clears an allergy (R9). Models give no calibrated
confidence, so none is invented: uncertainty is described in words (UNCERTAINTY_NOTE), and grams, when the model
offers them, are labelled "estimate".

Prompt and parsing are ported from the legacy demo (docs/reference/legacy_demo/app/backend/vlm.py), extended to ask
for optional gram estimates. The same prompt goes to every adapter so their results are comparable.
"""

import io
import json
import re
from dataclasses import dataclass, field
from typing import Literal, Protocol

from PIL import Image

PROMPT_VERSION = "v2-2026-12-18"
PROMPT = (
    "List the foods and ingredients you can see in this photo. "
    'Reply with only a JSON object like {"foods": [{"name": "white rice", "grams": 150}, '
    '{"name": "grilled chicken", "grams": 120}]}. '
    "Use short English names in lower case. Name only what is visible. Do not guess hidden ingredients, oils or "
    "sauces. grams is your rough estimate of the visible amount, or null if you cannot tell. "
    'If there is no food, reply {"foods": []}.'
)
UNCERTAINTY_NOTE = (
    "The model names what it can see, in its own words. It gives no confidence score, cannot see hidden ingredients, "
    "oil or sauces, and cannot weigh food: any grams are rough estimates. Check each food and its amount."
)
MAX_FOODS = 12
MODEL_IMAGE_SIDE = 1024

Outcome = Literal["ok", "no_food", "timeout", "unavailable", "error", "not_configured"]


@dataclass
class Prediction:
    name: str
    grams: float | None = None  # the model's estimate, never a measurement


@dataclass
class AnalyzerResult:
    """What every adapter returns. `outcome` is explicit: a failure is never an empty success (SI01)."""

    outcome: Outcome
    analyzer: str  # groq | ollama | remote | fake
    model_id: str
    model_version: str | None = None
    predictions: list[Prediction] = field(default_factory=list)
    raw_reply: str = ""  # first 2,000 characters, for audit; food names only, never personal data
    latency_ms: int | None = None
    message: str | None = None  # user-facing reason when the outcome is not "ok"
    usage: dict[str, int] = field(default_factory=dict)  # tokens, when the provider reports them


class IMealAnalyzer(Protocol):
    name: str
    model_id: str

    def analyze(self, jpeg: bytes, timeout_s: float) -> AnalyzerResult: ...

    def ready(self) -> tuple[bool, str]:
        """(ready, explanation) without sending a photo."""
        ...


def for_model(jpeg: bytes, side: int = MODEL_IMAGE_SIDE) -> bytes:
    """Downscale for the model (fewer tokens, faster); the stored photo is not changed. Strips metadata (EXIF)."""
    with Image.open(io.BytesIO(jpeg)) as im:
        rgb = im.convert("RGB")
        rgb.thumbnail((side, side))
        buf = io.BytesIO()
        rgb.save(buf, "JPEG", quality=85)
        return buf.getvalue()


_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)


def _clean(name: str) -> str:
    n = re.sub(r"^[\s\-\*\d\.\)\"']+|[\s\"'\.]+$", "", name).lower()
    return " ".join(n.split())


def _grams(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float | str):
        return None
    try:
        g = float(value)
    except ValueError:
        return None
    return round(g) if 1 <= g <= 2000 else None


def parse_reply(text: str) -> list[Prediction]:
    """Turn a reply into predictions. Accepts {"foods": [...]}, a JSON array of names or objects, or a plain list.

    Reasoning blocks (<think>…</think>) are dropped. Names are lower-cased, de-duplicated and limited to 12.
    """
    text = _THINK.sub("", text or "").strip()
    items: list[object] | None = None
    for pattern in (r"\{.*\}", r"\[.*\]"):
        m = re.search(pattern, text, re.S)
        if not m:
            continue
        try:
            value = json.loads(m.group(0))
        except ValueError:
            continue
        if isinstance(value, dict):
            value = value.get("foods", value.get("items"))
        if isinstance(value, list):
            items = value
            break
    if items is None:
        items = [x for x in re.split(r"[,\n;]|\band\b", re.sub(r"^[^:\n]*:\s*", "", text))]
    out: list[Prediction] = []
    seen: set[str] = set()
    for it in items:
        if isinstance(it, dict):
            name, grams = it.get("name"), _grams(it.get("grams"))
        else:
            name, grams = it, None
        if not isinstance(name, str | int | float) or isinstance(name, bool):
            continue
        n = _clean(str(name))
        if 1 < len(n) <= 40 and n not in seen:
            seen.add(n)
            out.append(Prediction(n, grams))
    return out[:MAX_FOODS]
