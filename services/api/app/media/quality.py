"""Photo quality checks that need no model (INC-03 task 2): file size, readable image, resolution, too dark, blurred.

Each failure has a code and a plain message telling the user what to do; the app then offers manual entry.
Thresholds are deliberately lenient: a borderline photo goes to the model, and the user confirms every food anyway.
"""

import io
from dataclasses import dataclass

from PIL import Image, ImageFilter, ImageStat, UnidentifiedImageError

MAX_BYTES = 8 * 1024 * 1024
MIN_SIDE = 320
MIN_BRIGHTNESS = 35.0  # mean luminance 0-255
MIN_SHARPNESS = 3.0  # std. deviation of the edge image of a 512 px greyscale copy, image border excluded
FORMATS = {"JPEG", "PNG", "WEBP"}


@dataclass
class Quality:
    ok: bool
    code: str  # ok | too_large | empty | not_an_image | unsupported_format | too_small | too_dark | too_blurry
    message: str
    width: int | None = None
    height: int | None = None
    brightness: float | None = None
    sharpness: float | None = None


def check_photo(data: bytes) -> Quality:
    if not data:
        return Quality(False, "empty", "The photo did not arrive. Take it again.")
    if len(data) > MAX_BYTES:
        return Quality(False, "too_large", "The photo is larger than 8 MB. Take it again; the app makes it smaller.")
    try:
        with Image.open(io.BytesIO(data)) as im:
            fmt = im.format or ""
            im.load()
            width, height = im.size
            grey = im.convert("L")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return Quality(False, "not_an_image", "This file cannot be read as a photo. Take the photo again.")
    if fmt not in FORMATS:
        return Quality(False, "unsupported_format", "Use a JPEG or PNG photo.", width, height)
    if min(width, height) < MIN_SIDE:
        return Quality(
            False, "too_small", f"The photo is too small ({width}×{height}). Take it again from closer.", width, height
        )
    small = grey.copy()
    small.thumbnail((512, 512))
    brightness = round(ImageStat.Stat(small).mean[0], 1)
    w, h = small.size
    edges = small.filter(ImageFilter.FIND_EDGES).crop((4, 4, w - 4, h - 4))  # the filter marks the border as an edge
    sharpness = round(ImageStat.Stat(edges).stddev[0], 1)
    if brightness < MIN_BRIGHTNESS:
        return Quality(
            False, "too_dark", "The photo is too dark. Turn on a light or move to a brighter place and try again.",
            width, height, brightness, sharpness,
        )  # fmt: skip
    if sharpness < MIN_SHARPNESS:
        return Quality(
            False, "too_blurry", "The photo is blurred. Hold the phone still and try again.",
            width, height, brightness, sharpness,
        )  # fmt: skip
    return Quality(True, "ok", "The photo can be analysed.", width, height, brightness, sharpness)
