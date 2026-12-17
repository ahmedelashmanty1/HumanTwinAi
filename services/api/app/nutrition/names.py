"""Name normalisation for food search and aliases (English, Arabic and Egyptian transliterations)."""

import re
import unicodedata

_ARABIC_MARKS = re.compile(r"[ً-ٰٟـ]")  # harakat, superscript alef, tatweel (as the KG does)
_ARABIC_FOLD = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ة": "ه", "ى": "ي", "ؤ": "و", "ئ": "ي"})
_PUNCT = re.compile(r"[\"'’‘`´,;:()\[\]{}!?.]")


def normalize_name(value: str) -> str:
    """Casefold, fold Arabic letter variants, drop diacritics and punctuation, collapse spaces.

    "Ta'meya" -> "tameya"; "أرز" -> "ارز"; "Rice,  white" -> "rice white".
    """
    value = unicodedata.normalize("NFKC", value).casefold()
    value = _ARABIC_MARKS.sub("", value).translate(_ARABIC_FOLD)
    value = _PUNCT.sub("", value).replace("-", " ").replace("_", " ")
    return " ".join(value.split())
