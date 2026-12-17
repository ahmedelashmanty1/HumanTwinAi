"""Download and load USDA FoodData Central (Foundation Foods + SR Legacy) into `food`, `food_nutrient`, `food_portion`.

Usage (from services/api, with the .env loaded):
    uv run python -m app.nutrition.fdc_load download   # fetch the CSV zips into FDC_DATA_DIR and record checksums
    uv run python -m app.nutrition.fdc_load load       # verify checksums, then load the zips into PostgreSQL
    uv run python -m app.nutrition.fdc_load load --subset   # load the small committed subset (CI and tests)
    uv run python -m app.nutrition.fdc_load subset     # rebuild data/fdc/subset from the zips (catalogue + aliases)

The raw zips are never committed (CLAUDE.md). `data/fdc/manifest.json` records each release: file name, URL, size,
SHA-256 and the download date; `load` refuses a file whose checksum differs. FDC data is public domain (CC0 1.0).

Loading is an upsert keyed by the FDC id, so `food_id`s stay stable across reloads (meals keep pointing at the same
food). A nutrient that FDC does not report for a food is not stored: unknown, never zero (FR10).
"""

import argparse
import asyncio
import csv
import hashlib
import io
import json
import sys
import urllib.request
import uuid
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import REPO_ROOT, get_settings
from app.db.models import Food, FoodNutrient, FoodPortion
from app.nutrition.nutrients import FDC_UNITS, NUTRIENTS

DATA_DIR = REPO_ROOT / "data" / "fdc"
MANIFEST = DATA_DIR / "manifest.json"
SUBSET_DIR = DATA_DIR / "subset"
BASE_URL = "https://fdc.nal.usda.gov/fdc-datasets/"
DATA_TYPES = {"foundation_food", "sr_legacy_food"}
FILES = ("food.csv", "food_nutrient.csv", "food_portion.csv", "measure_unit.csv", "food_category.csv", "nutrient.csv")

# The releases we load. Foundation Foods is updated twice a year; SR Legacy is final (2018).
RELEASES = {
    "foundation": "FoodData_Central_foundation_food_csv_2026-10-29",
    "sr_legacy": "FoodData_Central_sr_legacy_food_csv_2018-04",
}

FDC_TO_KEY = {fid: (n.key, n.unit, rank) for n in NUTRIENTS for rank, fid in enumerate(n.fdc_ids)}


# ---- release files --------------------------------------------------------------------------------------------


@dataclass
class Release:
    name: str  # e.g. FoodData_Central_sr_legacy_food_csv_2018-04
    zip_path: Path | None = None
    folder: Path | None = None  # a directory with the CSVs (the committed subset)

    def rows(self, file: str) -> Iterator[dict[str, str]]:
        if self.folder is not None:
            path = self.folder / file
            if not path.exists():
                return
            with path.open(newline="", encoding="utf-8") as fh:
                yield from csv.DictReader(fh)
            return
        assert self.zip_path is not None
        with zipfile.ZipFile(self.zip_path) as z:
            match = [n for n in z.namelist() if n.rsplit("/", 1)[-1] == file]
            if not match:
                return
            with z.open(match[0]) as raw:
                yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8", newline=""))


def data_dir() -> Path:
    return Path(get_settings().fdc_data_dir).expanduser()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_manifest() -> dict[str, Any]:
    if MANIFEST.exists():
        data: dict[str, Any] = json.loads(MANIFEST.read_text())
        return data
    return {"source": "USDA FoodData Central", "licence": "CC0 1.0 (public domain)", "releases": {}}


def write_manifest(manifest: dict[str, Any]) -> None:
    MANIFEST.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")


def download() -> None:
    target = data_dir()
    target.mkdir(parents=True, exist_ok=True)
    manifest = read_manifest()
    for key, name in RELEASES.items():
        path = target / f"{name}.zip"
        url = f"{BASE_URL}{name}.zip"
        if not path.exists():
            print(f"Downloading {url}")
            req = urllib.request.Request(url, headers={"User-Agent": "humantwin-fdc-loader"})  # noqa: S310 - fixed https URL
            with urllib.request.urlopen(req, timeout=120) as resp, path.open("wb") as out:  # noqa: S310
                while chunk := resp.read(1 << 20):
                    out.write(chunk)
        digest = sha256(path)
        known = manifest["releases"].get(key)
        if known and known.get("file") == path.name and known.get("sha256") != digest:
            sys.exit(f"Checksum of {path.name} differs from data/fdc/manifest.json; not overwriting the record.")
        if not known or known.get("file") != path.name:
            manifest["releases"][key] = {
                "file": path.name,
                "url": url,
                "bytes": path.stat().st_size,
                "sha256": digest,
                "downloaded": datetime.now(UTC).date().isoformat(),
            }
        print(f"{path.name}: {path.stat().st_size} bytes, sha256 {digest}")
    write_manifest(manifest)


def full_releases() -> list[Release]:
    manifest = read_manifest()["releases"]
    out = []
    for key, name in RELEASES.items():
        path = data_dir() / f"{name}.zip"
        if not path.exists():
            sys.exit(f"{path} is missing. Run: uv run python -m app.nutrition.fdc_load download")
        expected = manifest.get(key, {}).get("sha256")
        if expected != sha256(path):
            sys.exit(f"Checksum of {path.name} does not match data/fdc/manifest.json.")
        out.append(Release(name, zip_path=path))
    return out


def subset_releases() -> list[Release]:
    return [Release(name, folder=SUBSET_DIR / key) for key, name in RELEASES.items()]


# ---- parsing --------------------------------------------------------------------------------------------------


def _dec(value: str | None) -> Decimal | None:
    if value is None or not value.strip():
        return None
    try:
        return Decimal(value.strip())
    except InvalidOperation:
        return None


def _portion_label(amount: Decimal, unit: str, modifier: str, description: str) -> str:
    amt = format(amount.normalize(), "f")
    unit = "" if unit in ("undetermined", "") else unit
    modifier = modifier.strip()
    if modifier.replace(".", "").isdigit():  # Foundation sometimes puts an internal code here
        modifier = ""
    parts = [amt, unit, modifier] if (unit or modifier) else [amt, description.strip()]
    label = " ".join(p for p in parts if p)
    return label[:200]


@dataclass
class Parsed:
    foods: list[dict[str, Any]]
    nutrients: list[dict[str, Any]]
    portions: list[dict[str, Any]]


def parse(release: Release, only: set[str] | None = None) -> Parsed:
    categories = {r["id"]: r["description"] for r in release.rows("food_category.csv")}
    units = {r["id"]: r["name"] for r in release.rows("measure_unit.csv")}
    fdc_units = {r["id"]: r["unit_name"] for r in release.rows("nutrient.csv")}

    foods: dict[str, dict[str, Any]] = {}
    for r in release.rows("food.csv"):
        if r["data_type"] not in DATA_TYPES or (only is not None and r["fdc_id"] not in only):
            continue
        foods[r["fdc_id"]] = {
            "source_id": r["fdc_id"],
            "food_name": r["description"].strip()[:300],
            "data_type": r["data_type"],
            "category": categories.get(r.get("food_category_id") or ""),
            "fdc_release": release.name,
        }

    best: dict[tuple[str, str], tuple[int, Decimal, str, int]] = {}
    for r in release.rows("food_nutrient.csv"):
        fdc_id = r["fdc_id"]
        if fdc_id not in foods:
            continue
        nid = int(r["nutrient_id"])
        mapped = FDC_TO_KEY.get(nid)
        amount = _dec(r.get("amount"))
        if mapped is None or amount is None or amount < 0:
            continue
        key, unit, rank = mapped
        if FDC_UNITS.get(fdc_units.get(r["nutrient_id"], "")) != unit:
            continue  # unexpected unit: skip rather than guess a conversion
        current = best.get((fdc_id, key))
        if current is None or rank < current[0]:
            best[(fdc_id, key)] = (rank, amount, unit, nid)
    nutrients = [
        {"source_id": fdc_id, "nutrient_name": key, "amount": amount, "unit": unit, "fdc_nutrient_id": nid}
        for (fdc_id, key), (_, amount, unit, nid) in best.items()
    ]

    portions = []
    for r in release.rows("food_portion.csv"):
        if r["fdc_id"] not in foods:
            continue
        amount, grams = _dec(r.get("amount")) or Decimal(1), _dec(r.get("gram_weight"))
        if grams is None or grams <= 0 or amount <= 0:
            continue
        label = _portion_label(
            amount,
            units.get(r.get("measure_unit_id") or "", ""),
            r.get("modifier") or "",
            r.get("portion_description") or "",
        )
        if not label or label == format(amount.normalize(), "f"):
            continue
        portions.append(
            {
                "source_id": r["fdc_id"],
                "seq": int(r.get("seq_num") or 0) if (r.get("seq_num") or "").isdigit() else 0,
                "amount": amount,
                "label": label,
                "gram_weight": grams,
                "fdc_portion_id": r["id"],
            }
        )
    return Parsed(list(foods.values()), nutrients, portions)


# ---- loading --------------------------------------------------------------------------------------------------


def _chunks(rows: list[dict[str, Any]], size: int = 2000) -> Iterator[list[dict[str, Any]]]:
    for i in range(0, len(rows), size):
        yield rows[i : i + size]


async def load_parsed(db: AsyncSession, parsed: Parsed) -> dict[str, int]:
    if not parsed.foods:
        return {"foods": 0, "nutrients": 0, "portions": 0}
    for chunk in _chunks(parsed.foods):
        stmt = insert(Food).values([{"food_id": uuid.uuid4(), **f} for f in chunk])
        stmt = stmt.on_conflict_do_update(
            index_elements=[Food.source_id],
            set_={
                "food_name": stmt.excluded.food_name,
                "data_type": stmt.excluded.data_type,
                "category": stmt.excluded.category,
                "fdc_release": stmt.excluded.fdc_release,
            },
        )
        await db.execute(stmt)
    ids = {f["source_id"] for f in parsed.foods}
    id_map: dict[str, uuid.UUID] = {}
    id_list = list(ids)
    for i in range(0, len(id_list), 5000):
        rows = await db.execute(select(Food.source_id, Food.food_id).where(Food.source_id.in_(id_list[i : i + 5000])))
        id_map.update({s: fid for s, fid in rows.all()})
    food_ids = list(id_map.values())
    for i in range(0, len(food_ids), 5000):
        await db.execute(delete(FoodNutrient).where(FoodNutrient.food_id.in_(food_ids[i : i + 5000])))
        await db.execute(delete(FoodPortion).where(FoodPortion.food_id.in_(food_ids[i : i + 5000])))
    nutrient_rows = [
        {k: v for k, v in n.items() if k != "source_id"} | {"food_id": id_map[n["source_id"]]} for n in parsed.nutrients
    ]
    for chunk in _chunks(nutrient_rows, 20000):
        await db.execute(insert(FoodNutrient), chunk)  # executemany: SQLAlchemy batches under the parameter limit
    portion_rows = [
        {k: v for k, v in p.items() if k != "source_id"}
        | {"food_id": id_map[p["source_id"]], "portion_id": uuid.uuid4()}
        for p in parsed.portions
    ]
    for chunk in _chunks(portion_rows, 20000):
        await db.execute(insert(FoodPortion), chunk)
    return {"foods": len(parsed.foods), "nutrients": len(nutrient_rows), "portions": len(portion_rows)}


async def load(db: AsyncSession, releases: list[Release]) -> dict[str, dict[str, int]]:
    report = {}
    for release in releases:
        report[release.name] = await load_parsed(db, parse(release))
    return report


async def load_subset(db: AsyncSession) -> dict[str, dict[str, int]]:
    return await load(db, subset_releases())


# ---- subset (committed, for CI): the foods the catalogue, the aliases and the tests use ----------------------------


def subset_ids() -> set[str]:
    from app.catalogue.files import referenced_fdc_ids  # local import: avoids a cycle at module load

    return referenced_fdc_ids()


def write_subset() -> None:
    only = subset_ids()
    for key, release in zip(RELEASES, full_releases(), strict=True):
        folder = SUBSET_DIR / key
        folder.mkdir(parents=True, exist_ok=True)
        keep_food = {r["fdc_id"] for r in release.rows("food.csv") if r["fdc_id"] in only}
        for file in FILES:
            rows = list(release.rows(file))
            if file in ("food.csv", "food_nutrient.csv", "food_portion.csv"):
                rows = [r for r in rows if r["fdc_id"] in keep_food]
            if file == "food_nutrient.csv":
                rows = [r for r in rows if int(r["nutrient_id"]) in FDC_TO_KEY]
            if not rows:
                (folder / file).unlink(missing_ok=True)
                continue
            with (folder / file).open("w", newline="", encoding="utf-8") as fh:
                w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
                w.writeheader()
                w.writerows(rows)
        print(f"{key}: {len(keep_food)} foods in the subset")
    missing = only - {r["fdc_id"] for rel in subset_releases() for r in rel.rows("food.csv")}
    if missing:
        sys.exit(f"FDC ids referenced but not found in the releases: {sorted(missing)}")


async def _main(args: argparse.Namespace) -> None:
    from app.db.session import dispose_engine, session_factory

    releases = subset_releases() if args.subset else full_releases()
    async with session_factory()() as db, db.begin():
        report = await load(db, releases)
    await dispose_engine()
    for name, counts in report.items():
        print(f"{name}: {counts['foods']} foods, {counts['nutrients']} nutrient values, {counts['portions']} portions")
    if not args.subset:
        manifest = read_manifest()
        manifest["last_load"] = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "counts": report}
        write_manifest(manifest)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("download")
    p_load = sub.add_parser("load")
    p_load.add_argument("--subset", action="store_true", help="load data/fdc/subset instead of the full zips")
    sub.add_parser("subset")
    args = parser.parse_args()
    if args.command == "download":
        download()
    elif args.command == "subset":
        write_subset()
    else:
        asyncio.run(_main(args))


if __name__ == "__main__":
    main()
