"""Nutrient totals from confirmed grams and FDC values per 100 g (FR10, FR11).

Pure functions, no database. Unknown is never zero: if any item has no value for a nutrient, that nutrient's total is
marked incomplete and the items without a value are listed. The sum shown is then the sum of the known part only
("at least"). If no item has a value, the total is None (unknown).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from app.nutrition.nutrients import BY_KEY, CORE

HUNDRED = Decimal(100)
ONE_DECIMAL = Decimal("0.1")


@dataclass(frozen=True)
class Item:
    """One food in a meal: a label for messages, the grams eaten and the FDC values per 100 g (absent = unknown)."""

    label: str
    grams: Decimal
    per_100g: Mapping[str, Decimal]


@dataclass
class Total:
    key: str
    value: Decimal | None = None  # exact sum of the known part; None when no item has a value
    missing: list[str] = field(default_factory=list)  # labels of the items without a value

    @property
    def complete(self) -> bool:
        return not self.missing

    def as_dict(self) -> dict[str, object]:
        d = BY_KEY[self.key]
        return {
            "key": self.key,
            "label": d.label,
            "unit": d.unit,
            "value": None if self.value is None else float(rounded(self.value)),
            "complete": self.complete,
            "missing_from": list(self.missing),
        }


def rounded(value: Decimal) -> Decimal:
    """Display rounding (one decimal, half up). Totals are summed unrounded and rounded once at the end."""
    return value.quantize(ONE_DECIMAL, rounding=ROUND_HALF_UP)


def item_amount(item: Item, key: str) -> Decimal | None:
    per = item.per_100g.get(key)
    return None if per is None else per * item.grams / HUNDRED


def totals(items: Iterable[Item], keys: Sequence[str] = CORE) -> dict[str, Total]:
    out = {k: Total(k) for k in keys}
    for item in items:
        for k in keys:
            amount = item_amount(item, k)
            t = out[k]
            if amount is None:
                t.missing.append(item.label)
            else:
                t.value = amount if t.value is None else t.value + amount
    return out


def summary(items: Sequence[Item], keys: Sequence[str] = CORE) -> dict[str, object]:
    """API shape: the nutrient list plus whether the whole set is complete."""
    ts = totals(items, keys)
    return {
        "complete": all(t.complete for t in ts.values()),
        "nutrients": [ts[k].as_dict() for k in keys],
    }
