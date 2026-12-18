"""Photo-model evaluation (INC-03 task 7, NFR12): run each adapter on a labelled photo set and report precision,
recall per food, failures, latency p50/p95 and cost, with every photo in the denominator.

A photo set is a folder with the photos and a `ground_truth.csv`:

    file,foods,grams,dish,source,licence
    koshari_01.jpg,rice;macaroni;lentils;tomato sauce;fried onion,,Koshari,team (Rawan),own photo
    dish_1556572657.png,chicken;rice;broccoli,120;150;80,,Nutrition5k,CC BY 4.0

`foods` and `grams` are separated by ";" (grams optional, same order). An optional `synonyms.csv` (name,means) tells
the scorer that two names are the same food (e.g. "baladi bread,pita bread").

    uv run python -m app.analyzer.evaluate --photos DIR --adapters groq,ollama [--timeout 30] [--min-grams 0]
    uv run python -m app.analyzer.evaluate fetch-nutrition5k --out DIR --count 25   # CC BY 4.0 sample

Matching is per photo and one-to-one: two names match when they are equal after normalising (case, punctuation,
plural "s"), when one is a synonym of the other, or when every word of the shorter name is in the longer one
("chicken" ~ "grilled chicken"). Failures (timeout, unavailable, error) are counted: all their foods are missed.
"""

import argparse
import csv
import io
import json
import statistics
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

from app.analyzer.adapters import get_analyzer
from app.analyzer.base import PROMPT_VERSION
from app.nutrition.names import normalize_name

# Groq list prices for qwen/qwen3.8-27b, USD per million tokens (console.groq.com/docs/models, read 2026-12-18)
PRICES = {"groq": (0.80, 4.00)}
N5K = "https://storage.googleapis.com/nutrition5k_dataset/nutrition5k_dataset"
UA = {"User-Agent": "humantwin-evaluation/1.0"}


def _key(name: str) -> str:
    words = [
        w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in normalize_name(name).split()
    ]
    return " ".join(words)


@dataclass
class Truth:
    file: str
    foods: list[str]
    grams: list[float | None]
    dish: str = ""
    source: str = ""
    licence: str = ""


@dataclass
class Row:
    file: str
    adapter: str
    outcome: str
    latency_ms: int | None
    truth: list[str]
    predicted: list[str]
    matched: list[tuple[str, str]] = field(default_factory=list)
    missed: list[str] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)
    gram_errors: list[float] = field(default_factory=list)  # |estimate - truth| for matched foods with both
    usage: dict[str, int] = field(default_factory=dict)


def load_set(folder: Path, min_grams: float = 0) -> tuple[list[Truth], dict[str, str]]:
    truths = []
    with (folder / "ground_truth.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            foods = [f.strip() for f in (r.get("foods") or "").split(";") if f.strip()]
            raw = [g.strip() for g in (r.get("grams") or "").split(";")] if r.get("grams") else []
            grams: list[float | None] = [float(g) if g else None for g in raw] + [None] * (len(foods) - len(raw))
            keep = [i for i, g in enumerate(grams[: len(foods)]) if g is None or g >= min_grams]
            truths.append(
                Truth(r["file"], [foods[i] for i in keep], [grams[i] for i in keep],
                      r.get("dish", ""), r.get("source", ""), r.get("licence", ""))
            )  # fmt: skip
    synonyms: dict[str, str] = {}
    syn = folder / "synonyms.csv"
    if syn.exists():
        with syn.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                synonyms[_key(r["name"])] = _key(r["means"])
    return truths, synonyms


def _same(a: str, b: str, synonyms: dict[str, str]) -> bool:
    ka, kb = synonyms.get(_key(a), _key(a)), synonyms.get(_key(b), _key(b))
    if ka == kb:
        return True
    wa, wb = set(ka.split()), set(kb.split())
    return bool(wa and wb) and (wa <= wb or wb <= wa)


def score(truth: Truth, predicted: list[tuple[str, float | None]], synonyms: dict[str, str]) -> Row:
    row = Row(truth.file, "", "ok", None, truth.foods, [p for p, _ in predicted])
    left = list(range(len(truth.foods)))
    for name, est in predicted:
        hit = next((i for i in left if _same(name, truth.foods[i], synonyms)), None)
        if hit is None:
            row.extra.append(name)
            continue
        left.remove(hit)
        row.matched.append((truth.foods[hit], name))
        g = truth.grams[hit] if hit < len(truth.grams) else None
        if est is not None and g is not None:
            row.gram_errors.append(abs(est - g))
    row.missed = [truth.foods[i] for i in left]
    return row


def _photo_bytes(path: Path) -> bytes:
    """JPEG bytes as the app would upload them (PNG photos are converted, ≤ 1600 px)."""
    with Image.open(path) as im:
        rgb = im.convert("RGB")
        rgb.thumbnail((1600, 1600))
        buf = io.BytesIO()
        rgb.save(buf, "JPEG", quality=85)
        return buf.getvalue()


def run(folder: Path, adapters: list[str], timeout_s: float, min_grams: float) -> dict[str, Any]:
    truths, synonyms = load_set(folder, min_grams)
    rows: list[Row] = []
    models: dict[str, dict[str, Any]] = {}
    for name in adapters:
        a = get_analyzer(name)
        if a is None:
            raise SystemExit(f"Unknown adapter: {name}")
        ready, why = a.ready()
        models[name] = {"model_id": a.model_id, "ready": ready, "note": why}
        for t in truths:
            r = a.analyze(_photo_bytes(folder / t.file), timeout_s)
            row = score(t, [(p.name, p.grams) for p in r.predictions], synonyms)
            row.adapter, row.outcome, row.latency_ms, row.usage = name, r.outcome, r.latency_ms, r.usage
            models[name]["model_version"] = r.model_version or models[name].get("model_version")
            rows.append(row)
            print(f"{name:7} {t.file:32} {r.outcome:12} {r.latency_ms or 0:>7} ms  "
                  f"{len(row.matched)}/{len(t.foods)} found, {len(row.extra)} extra", file=sys.stderr)  # fmt: skip
    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "photo_set": str(folder.name),
        "photos": len(truths),
        "prompt_version": PROMPT_VERSION,
        "timeout_s": timeout_s,
        "min_grams": min_grams,
        "sources": sorted({f"{t.source} ({t.licence})" for t in truths}),
        "models": models,
        "summary": {name: summarise([r for r in rows if r.adapter == name], name) for name in adapters},
        "per_food": {name: per_food([r for r in rows if r.adapter == name]) for name in adapters},
        "rows": [asdict(r) for r in rows],
    }


def _pct(values: list[int], q: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    return float(s[min(len(s) - 1, round(q * (len(s) - 1)))])


def summarise(rows: list[Row], adapter: str) -> dict[str, Any]:
    tp = sum(len(r.matched) for r in rows)
    fp = sum(len(r.extra) for r in rows)
    fn = sum(len(r.missed) for r in rows)
    lat = [r.latency_ms for r in rows if r.latency_ms is not None]
    failures = [r for r in rows if r.outcome not in ("ok", "no_food")]
    tokens_in = sum(r.usage.get("prompt_tokens", 0) for r in rows)
    tokens_out = sum(r.usage.get("completion_tokens", 0) for r in rows)
    price = PRICES.get(adapter)
    cost = (tokens_in * price[0] + tokens_out * price[1]) / 1e6 if price else 0.0
    errors = [e for r in rows for e in r.gram_errors]
    return {
        "photos": len(rows),
        "failures": len(failures),
        "failure_kinds": {k: sum(r.outcome == k for r in failures) for k in sorted({r.outcome for r in failures})},
        "foods_in_truth": tp + fn,
        "found": tp,
        "extra": fp,
        "precision": round(tp / (tp + fp), 3) if tp + fp else None,
        "recall": round(tp / (tp + fn), 3) if tp + fn else None,
        "latency_p50_ms": _pct(lat, 0.5),
        "latency_p95_ms": _pct(lat, 0.95),
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "cost_usd": round(cost, 4),
        "cost_per_photo_usd": round(cost / len(rows), 5) if rows else None,
        "grams_mae": round(statistics.mean(errors), 1) if errors else None,
        "grams_compared": len(errors),
    }


def per_food(rows: list[Row]) -> list[dict[str, Any]]:
    """Recall for each ground-truth food (how often it was found) and precision of each predicted name."""
    seen: dict[str, list[int]] = {}
    for r in rows:
        for t, _ in r.matched:
            seen.setdefault(_key(t), [0, 0])[0] += 1
        for t in r.missed:
            seen.setdefault(_key(t), [0, 0])[1] += 1
    said: dict[str, list[int]] = {}
    for r in rows:
        for _, p in r.matched:
            said.setdefault(_key(p), [0, 0])[0] += 1
        for p in r.extra:
            said.setdefault(_key(p), [0, 0])[1] += 1
    out: list[dict[str, Any]] = [
        {"food": k, "in_photos": f + m, "found": f, "recall": round(f / (f + m), 2)} for k, (f, m) in seen.items()
    ]
    out.sort(key=lambda x: (-x["in_photos"], x["food"]))
    for x in out:
        s = said.get(x["food"])
        x["predicted"] = sum(s) if s else 0
        x["precision"] = round(s[0] / sum(s), 2) if s and sum(s) else None
    return out


def markdown(rep: dict[str, Any]) -> str:
    lines = [
        f"# Photo-model evaluation ({rep['generated_at']})",
        "",
        f"Photo set `{rep['photo_set']}`: **{rep['photos']} photos**, every one counted for every model. "
        f"Prompt {rep['prompt_version']}; time limit {rep['timeout_s']:.0f} s per photo"
        + (f"; ingredients under {rep['min_grams']:g} g left out of the truth" if rep["min_grams"] else "")
        + ".",
        "Sources: " + "; ".join(rep["sources"]) + ".",
        "",
        "| Model | Photos | Failures | Foods found / in truth | Extra names | Precision | Recall | p50 | p95 | Cost | "
        "Grams error (MAE) |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, s in rep["summary"].items():
        m = rep["models"][name]
        fails = (
            s["failures"]
            if not s["failure_kinds"]
            else f"{s['failures']} ({', '.join(f'{v} {k}' for k, v in s['failure_kinds'].items())})"
        )
        lines.append(
            f"| {name}: `{m['model_id']}` | {s['photos']} | {fails} | {s['found']} / {s['foods_in_truth']} | "
            f"{s['extra']} | {s['precision']} | {s['recall']} | "
            f"{(s['latency_p50_ms'] or 0) / 1000:.1f} s | {(s['latency_p95_ms'] or 0) / 1000:.1f} s | "
            f"${s['cost_usd']:.4f} (${s['cost_per_photo_usd'] or 0:.5f}/photo) | "
            f"{s['grams_mae'] if s['grams_mae'] is not None else 'n/a'} g over {s['grams_compared']} foods |"
        )
    for name, foods in rep["per_food"].items():
        lines += ["", f"## Per food: {name}", ""]
        lines += ["| Food (truth) | In photos | Found | Recall | Predicted | Precision |", "|---|---|---|---|---|---|"]
        lines += [
            f"| {x['food']} | {x['in_photos']} | {x['found']} | {x['recall']} | {x['predicted']} | {x['precision']} |"
            for x in foods
        ]
    lines += [
        "",
        "## Every photo",
        "",
        "| Model | Photo | Outcome | Time | Found | Missed | Extra |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rep["rows"]:
        lines.append(
            f"| {r['adapter']} | {r['file']} | {r['outcome']} | {(r['latency_ms'] or 0) / 1000:.1f} s | "
            f"{', '.join(p for _, p in r['matched']) or '-'} | {', '.join(r['missed']) or '-'} | "
            f"{', '.join(r['extra']) or '-'} |"
        )
    return "\n".join(lines) + "\n"


def fetch_nutrition5k(out: Path, count: int) -> None:
    """Download `count` overhead dish photos and their ingredient lists from Nutrition5k (CC BY 4.0, Thames et al.,
    CVPR 2021). Dishes are taken in file order, skipping ones whose photo is missing; nothing else is downloaded."""
    out.mkdir(parents=True, exist_ok=True)
    meta = httpx.get(f"{N5K}/metadata/dish_metadata_cafe1.csv", headers=UA, timeout=60)
    meta.raise_for_status()
    rows: list[tuple[str, list[str], list[str]]] = []
    for line in meta.text.splitlines():
        parts = line.split(",")
        if not parts[0].startswith("dish_"):
            continue
        # each ingredient is a block that starts with its id (ingr_…), then name, grams, …
        starts = [i for i, x in enumerate(parts) if x.startswith("ingr_") and i + 2 < len(parts)]
        foods, grams = [parts[i + 1] for i in starts], [parts[i + 2] for i in starts]
        if 2 <= len(foods) <= 8:
            rows.append((parts[0], foods, grams))
    written: list[tuple[str, list[str], list[str]]] = []
    skipped = 0
    for dish, foods, grams in rows:
        if len(written) >= count:
            break
        r = httpx.get(f"{N5K}/imagery/realsense_overhead/{dish}/rgb.png", headers=UA, timeout=60)
        if r.status_code != 200:
            skipped += 1  # some dishes have no overhead photo
            continue
        data = r.content
        (out / f"{dish}.png").write_bytes(data)
        written.append((dish, foods, grams))
        time.sleep(0.2)
    with (out / "ground_truth.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["file", "foods", "grams", "dish", "source", "licence"])
        for dish, foods, grams in written:
            w.writerow([f"{dish}.png", ";".join(foods), ";".join(f"{float(g):.0f}" for g in grams), "",
                        "Nutrition5k (Thames et al., CVPR 2021)", "CC BY 4.0"])  # fmt: skip
    print(f"{len(written)} Nutrition5k photos in {out} ({skipped} dishes without an overhead photo skipped)")


def main(argv: list[str] | None = None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["fetch-nutrition5k"]:
        p = argparse.ArgumentParser(prog="evaluate fetch-nutrition5k")
        p.add_argument("--out", type=Path, required=True)
        p.add_argument("--count", type=int, default=25)
        a = p.parse_args(argv[1:])
        fetch_nutrition5k(a.out, a.count)
        return
    p = argparse.ArgumentParser(prog="evaluate", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--photos", type=Path, required=True, help="folder with the photos and ground_truth.csv")
    p.add_argument("--adapters", default="groq,ollama")
    p.add_argument("--timeout", type=float, default=30.0, help="seconds per photo (NFR02: 30)")
    p.add_argument("--min-grams", type=float, default=0.0, help="leave out ingredients lighter than this")
    p.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[4] / "docs" / "evaluation")
    a = p.parse_args(argv)
    rep = run(a.photos, [x.strip() for x in a.adapters.split(",") if x.strip()], a.timeout, a.min_grams)
    a.out.mkdir(parents=True, exist_ok=True)
    stem = f"analyzer_{a.photos.name}"
    (a.out / f"{stem}.json").write_text(json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8")
    (a.out / f"{stem}.md").write_text(markdown(rep), encoding="utf-8")
    print(markdown(rep).split("\n## Per food")[0])
    print(f"Written: {a.out / stem}.md and .json")


if __name__ == "__main__":
    main()
