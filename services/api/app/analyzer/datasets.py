"""Evaluation photo sets (INC-03 task 7): fetch the open datasets and turn each into the common ground_truth.csv.

All sources are openly licensed; photos stay outside git (the default root is the project's download folder).

| Source | Licence | Labels used |
|---|---|---|
| January Food Benchmark (JFB), 1,000 app photos, many cuisines | CC BY 4.0 (paper) | ingredient names |
| GT-Mensa 2025 (Marchetti et al., Nutrients 2026), 200 canteen photos | CC BY 4.0 | foods + weighed grams |
| Nutrition5k (Thames et al., CVPR 2021), overhead dish photos | CC BY 4.0 | ingredients + weighed grams |
| EgMM-Corpus (Egyptian culture, 2025), 45 Egyptian dishes | MIT (dataset card) | dish name only |

    uv run python -m app.analyzer.datasets fetch-egmm --root DIR
    uv run python -m app.analyzer.datasets build --root DIR      # writes DIR/ground_truth.csv and synonyms.csv
"""

import argparse
import ast
import csv
import json
from pathlib import Path
from typing import Any

import httpx

from app.analyzer.evaluate import UA, fetch_nutrition5k

DEFAULT_ROOT = Path.home() / "Downloads" / "digital twin environment" / "datasets" / "eval"
HF = "https://huggingface.co/datasets/Anwar12/EgMM-Corpus"
EGMM_FOOD_IDS = range(279, 324)  # concepts 279-323 are dishes (concepts.csv); the rest are places and crafts

# Names a model may use for the same Egyptian dish or food (variant -> canonical). Spellings vary a lot.
SYNONYMS: dict[str, list[str]] = {
    "kushari": ["koshari", "koshary", "kosheri", "kushary"],
    "taameya": ["ta'ameya", "ta'meya", "tamiya", "falafel", "egyptian falafel"],
    "falafel egypt": ["falafel", "taameya", "ta'meya", "egyptian falafel"],
    "ful medames": ["foul medames", "ful", "foul", "fava beans", "fava bean stew", "fava bean", "broad beans"],
    "ful nabed": ["fava bean soup", "split fava bean soup", "bessara"],
    "bessara": ["besara", "fava bean dip", "fava bean puree"],
    "mulukhiyah": ["molokhia", "molokhiya", "mloukhia", "jute leaves", "jute leaf stew"],
    "aish baladi": ["baladi bread", "egyptian bread", "pita bread", "pita", "flatbread", "aish"],
    "aish merahrah": ["corn bread", "fenugreek bread", "flatbread"],
    "hawawshi": ["hawawshi sandwich", "stuffed pita", "meat stuffed bread"],
    "kunafah": ["kunafa", "konafa", "knafeh", "kunefe"],
    "qatayef": ["atayef", "katayef"],
    "macaroni bechamel": ["macarona bechamel", "pasta bechamel", "baked pasta", "baked macaroni", "pastitsio"],
    "bamya": ["okra", "okra stew", "bamia"],
    "umm ali": ["om ali", "bread pudding"],
    "mahalabia": ["muhallebi", "milk pudding", "rice pudding"],
    "warak enab egypt": ["warak enab", "stuffed grape leaves", "stuffed vine leaves", "dolma", "dolmades"],
    "rozz meammar": ["roz meammar", "baked rice", "rice casserole"],
    "samak mashwi": ["grilled fish"],
    "sayadiyah egypt": ["sayadieh", "fish with rice", "fish and rice"],
    "kebda eskandarani": ["kebda", "liver", "alexandrian liver", "fried liver"],
    "shawarma egypt": ["shawarma", "chicken shawarma", "beef shawarma"],
    "shakshouka egypt": ["shakshuka", "shakshouka", "eggs in tomato sauce"],
    "hummus egypt": ["hummus", "houmous"],
    "labneh egypt": ["labneh", "strained yogurt"],
    "kahk": ["ka'ak", "kahk cookies", "eid cookies", "butter cookies"],
    "fetir meshaltet": ["feteer", "feteer meshaltet", "layered pastry", "flaky pastry"],
    "fatayer egypt": ["fatayer", "savory pastry", "stuffed pastry"],
    "luqmat al qadi": ["zalabia", "zalabya", "loukoumades", "fried dough balls", "lokma"],
    "torly": ["mixed vegetable casserole", "vegetable stew", "turli"],
    "eggah": ["egyptian omelette", "omelette", "frittata"],
    "freekeh": ["freekah", "green wheat"],
    "duqqa": ["dukkah", "duqqah"],
    "domiati": ["domiati cheese", "white cheese"],
    "rumicheese": ["rumi cheese", "roumy cheese", "hard cheese"],
    "areesh": ["areesh cheese", "cottage cheese"],
    "fesikh": ["feseekh", "salted fish", "fermented fish"],
    "michoteta": ["mish", "cheese salad", "feta salad"],
    "kamounia egypt": ["kamounia", "beef stew", "cumin stew"],
    "sobia": ["sobya", "coconut drink", "coconut milk drink"],
    "siwa oasis dates": ["dates", "date fruit"],
    "zaatar egypt": ["zaatar", "za'atar"],
    "mahleb egypt": ["mahleb", "mahlab"],
    "meshbek egypt": ["meshabek", "honey sweets", "syrup sweets"],
    "tarb": ["kofta in caul fat", "kofta", "grilled kofta"],
}


def _dish_label(concept: str) -> str:
    return concept.replace("-", " ").strip().lower()


def fetch_egmm(root: Path) -> int:
    """Download the 45 Egyptian dish folders of EgMM-Corpus (about 12 photos each)."""
    out = root / "egmm"
    out.mkdir(parents=True, exist_ok=True)
    concepts = httpx.get(f"{HF}/resolve/main/concepts.csv", headers=UA, timeout=60, follow_redirects=True)
    concepts.raise_for_status()
    (out / "concepts.csv").write_text(concepts.text, encoding="utf-8")
    n = 0
    for cid in EGMM_FOOD_IDS:
        tree = httpx.get(f"https://huggingface.co/api/datasets/Anwar12/EgMM-Corpus/tree/main/conceptImgDataset/{cid}",
                         headers=UA, timeout=60)  # fmt: skip
        if tree.status_code == 404:  # a few concepts have no image folder
            continue
        tree.raise_for_status()
        folder = out / str(cid)
        folder.mkdir(exist_ok=True)
        for item in tree.json():
            name = item["path"].rsplit("/", 1)[-1]
            if item.get("type") != "file" or not name.lower().endswith((".jpg", ".jpeg", ".png")):
                continue
            target = folder / name
            if not target.exists():
                r = httpx.get(f"{HF}/resolve/main/{item['path']}", headers=UA, timeout=60, follow_redirects=True)
                r.raise_for_status()
                target.write_bytes(r.content)
            n += 1
    return n


def _decode_list(text: str) -> list[str]:
    """JFB stores lists JSON-encoded inside a quoted string, sometimes twice: decode until a list appears."""
    value: Any = text
    for _ in range(3):
        if not isinstance(value, str):
            break
        try:
            value = json.loads(value)
        except ValueError:
            try:
                value = ast.literal_eval(value)
            except (ValueError, SyntaxError):
                return []
    return [str(x).strip() for x in value] if isinstance(value, list) else []


def _rows_jfb(root: Path) -> list[dict[str, str]]:
    base = root / "jfb" / "food-scan-benchmark-dataset"
    rows = []
    with (base / "food_scan_bench_v1.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            names = _decode_list(r.get("ingredient_names") or "[]")
            foods = [n for n in dict.fromkeys(names) if n and n.lower() != "none"]
            if foods:
                rows.append({"file": f"jfb/food-scan-benchmark-dataset/fsb_images/{r['image_filename']}",
                             "foods": ";".join(foods), "grams": "", "dish": "",
                             "source": "January Food Benchmark", "licence": "CC BY 4.0"})  # fmt: skip
    return rows


def _rows_mensa(root: Path) -> list[dict[str, str]]:
    repo = root / "mensa" / "repo"
    per: dict[str, list[tuple[str, str]]] = {}
    with (repo / "labels_flat.csv").open(encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            per.setdefault(r["image"], []).append((r["food"].strip(), r["portion"]))
    return [
        {
            "file": f"mensa/repo/GT_Mensa_2025/resized_images/{img}",
            "foods": ";".join(f for f, _ in items),
            "grams": ";".join(f"{float(g):.0f}" if g else "" for _, g in items),
            "dish": "",
            "source": "GT-Mensa 2025",
            "licence": "CC BY 4.0",
        }  # fmt: skip
        for img, items in sorted(per.items())
    ]


def _rows_n5k(root: Path) -> list[dict[str, str]]:
    gt = root / "nutrition5k" / "ground_truth.csv"
    with gt.open(encoding="utf-8") as fh:
        return [{**r, "file": f"nutrition5k/{r['file']}", "source": "Nutrition5k", "licence": "CC BY 4.0"}
                for r in csv.DictReader(fh)]  # fmt: skip


def _rows_egmm(root: Path) -> list[dict[str, str]]:
    base = root / "egmm"
    with (base / "concepts.csv").open(encoding="utf-8") as fh:
        names = {int(r["id"]): r["Concept"] for r in csv.DictReader(fh)}
    rows = []
    for cid in EGMM_FOOD_IDS:
        folder = base / str(cid)
        for img in sorted(folder.glob("*")) if folder.is_dir() else []:
            rows.append({"file": f"egmm/{cid}/{img.name}", "foods": "", "grams": "", "dish": _dish_label(names[cid]),
                         "source": "EgMM-Corpus (Egyptian dishes)", "licence": "MIT"})  # fmt: skip
    return rows


def build(root: Path) -> dict[str, int]:
    """Write root/ground_truth.csv (all sources present) and root/synonyms.csv. Returns photos per source."""
    rows: list[dict[str, str]] = []
    counts: dict[str, int] = {}
    for label, fn, marker in (
        ("January Food Benchmark", _rows_jfb, "jfb/food-scan-benchmark-dataset/food_scan_bench_v1.csv"),
        ("GT-Mensa 2025", _rows_mensa, "mensa/repo/labels_flat.csv"),
        ("Nutrition5k", _rows_n5k, "nutrition5k/ground_truth.csv"),
        ("EgMM-Corpus (Egyptian dishes)", _rows_egmm, "egmm/concepts.csv"),
    ):
        if (root / marker).exists():
            got = [r for r in fn(root) if (root / r["file"]).exists()]
            counts[label] = len(got)
            rows += got
    with (root / "ground_truth.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, ["file", "foods", "grams", "dish", "source", "licence"])
        w.writeheader()
        w.writerows(rows)
    with (root / "synonyms.csv").open("w", newline="", encoding="utf-8") as fh:
        w2 = csv.writer(fh)
        w2.writerow(["name", "means"])
        for canonical, variants in SYNONYMS.items():
            for v in variants:
                w2.writerow([v, canonical])
    (root / "sources.json").write_text(json.dumps(counts, indent=2), encoding="utf-8")
    return counts


def main() -> None:
    p = argparse.ArgumentParser(prog="datasets")
    p.add_argument("command", choices=["fetch-egmm", "fetch-nutrition5k", "build"])
    p.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    p.add_argument("--count", type=int, default=300, help="Nutrition5k photos")
    a = p.parse_args()
    if a.command == "fetch-egmm":
        print(f"{fetch_egmm(a.root)} EgMM dish photos in {a.root / 'egmm'}")
    elif a.command == "fetch-nutrition5k":
        fetch_nutrition5k(a.root / "nutrition5k", a.count)
    else:
        print(json.dumps(build(a.root), indent=2))


if __name__ == "__main__":
    main()
