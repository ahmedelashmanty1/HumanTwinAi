"""How well quick add understands real sentences: data/eval/quick_add_sentences.csv, English and Egyptian Arabic.

    uv run python -m app.assistant.evaluate [rules|auto] [dev|heldout|all]

`rules` uses the fixed rules only; `auto` adds the configured language model for what the rules cannot read. A sentence
is right only when every record, number and day is right. A wrong record is counted apart from "not understood".
"""

import asyncio
import csv
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from app.assistant.quick_add import Parsed, parse
from app.assistant.understand import understand
from app.core.config import REPO_ROOT

NOW = datetime(2026, 12, 19, 20, 0, tzinfo=timezone(timedelta(hours=2)))
FILE = REPO_ROOT / "data" / "eval" / "quick_add_sentences.csv"


def _matches(want: str, got: dict[str, Any]) -> bool:
    kind, *rest = want.split()
    if got["record_type"] != kind:
        return False
    at = got.get("end") or got.get("at")
    back = (NOW.date() - at.date()).days if at else None
    options = dict(r.split("=", 1) for r in rest if "=" in r)
    plain = [r for r in rest if "=" not in r]
    if "day" in options and back != -int(options["day"]):
        return False
    if "day" not in options and kind != "sleep" and back != 0:
        return False
    if kind == "exercise":
        minutes, km = options.get("min"), options.get("km")
        return (
            got["exercise"] in plain[0].split("/")
            and got.get("minutes") == (int(minutes) if minutes else None)
            and (abs(float(got.get("distance_km") or 0) - float(km or 0)) < 0.05)
        )
    if kind == "sleep":
        if plain:
            return bool(got.get("start")) and f"{got['start']:%H:%M}-{got['end']:%H:%M}" == plain[0]
        return got.get("minutes") == int(options["min"])
    if kind == "symptom":
        return True
    value = got.get({"weight": "weight_kg", "steps": "steps"}.get(kind, "score"))
    return value is not None and abs(float(value) - float(plain[0])) < 0.11


def judge(expected: str, found: Parsed) -> str:
    """right | wrong (something false would be proposed) | missed (nothing proposed, though it should)."""
    if expected.startswith("none"):
        if found.records:
            return "wrong"
        hint = expected.partition("hint=")[2] or None
        return "right" if found.hint == hint else "missed"
    if not found.records:
        return "missed"
    want = expected.split(" + ")
    ok = len(want) == len(found.records) and all(any(_matches(w, r) for r in found.records) for w in want)
    return "right" if ok else "wrong"


async def main(mode: str, split: str) -> None:
    with FILE.open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if split in ("all", r["split"])]
    count: dict[tuple[str, str], int] = {}
    times: list[float] = []
    for r in rows:
        t0 = time.monotonic()
        found = parse(r["text"], NOW) if mode == "rules" else await understand(r["text"], NOW)
        if found.read_by == "model":
            times.append(time.monotonic() - t0)
        result = judge(r["expected"], found)
        count[r["language"], result] = count.get((r["language"], result), 0) + 1
        if result != "right":
            # these are our own test sentences, never a user's
            print(
                f"{result:6} [{found.read_by}] {r['text']} | want {r['expected']} | got {found.records or found.reason}"
            )
    for lang in ("en", "ar"):
        n = sum(v for (lg, _), v in count.items() if lg == lang)
        print(lang, n, {k: count.get((lang, k), 0) for k in ("right", "wrong", "missed")})
    if times:
        times.sort()
        print(f"model used {len(times)}x, median {times[len(times) // 2]:.1f} s, slowest {times[-1]:.1f} s")


if __name__ == "__main__":
    args = sys.argv[1:] + ["auto", "dev"][len(sys.argv) - 1 :]
    asyncio.run(main(args[0], args[1]))
