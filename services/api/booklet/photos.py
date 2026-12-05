"""Photo preparation: what the vision model gets, and what the pharmacist is warned about.

All in memory; photos are never written to disk.
1. Open with Pillow. Anything that is not an image gets `not_an_image:n` and no model call.
2. Apply the EXIF orientation: phones store a portrait shot as landscape pixels plus a tag.
3. RGB, longest side at most MAX_SIDE. A 12-megapixel phone photo would cost about four times
   the image tokens and time, for no gain: the full 1920 px read no better than 1500 px.
4. Re-encode as JPEG without metadata: GPS position, device and time never reach the model.
5. Quality checks: too small, very dark, blurry. A warning means "rows of this photo may be
   missing or wrong, retake it"; the photo is still read.

No enhancement (sharpen, contrast, deskew) and no augmentation. We do not train the model, so
training-style augmentation has nothing to improve, and reading each photo twice in variants
doubles cost and waiting. In the eval the model read dim, tilted, glared and noisy photos about
as well as clean ones, and what blur destroys sharpening cannot bring back. Augmentation is used
only to test robustness: eval/latency/eval_booklet.py, results in eval/latency/booklet_results.md.
Pillow comes with pdfplumber (uv.lock); numpy is not a dependency, so the checks use Pillow only.
"""

from __future__ import annotations

import base64
import io
from dataclasses import dataclass, field

from PIL import Image, ImageFilter, ImageOps, ImageStat, UnidentifiedImageError

# Longest side sent to the model. 1920 px (the booklet photos' own size; phone photos are larger):
# on compressed, noisy and tilted photos 23 silent errors instead of 30 and the engine's verdicts
# right for 32 booklets of 40 instead of 27, rows right equal, the same time (eval 05.12 evening,
# 2 runs x 4 conditions). An earlier run had kept 1500 px; that run lost no birth date this time.
MAX_SIDE = 1920
JPEG_QUALITY = 90

# Quality thresholds, measured on a grayscale copy with the longest side at CHECK_SIDE (so that
# they do not depend on the camera's resolution). Calibrated on the 12 booklet photos and their
# augmented variants (eval/latency/booklet_results.md): a warning fires where the model lost rows
# (small, blurred, very dark) and not where it read as well as on clean photos (dim, glare, flash,
# noise, tilt), so that the pharmacist does not learn to ignore it.
CHECK_SIDE = 1000
SMALL_BELOW = 1200  # longest side of the upload, px
# Paper brightness = 95th percentile of the gray levels: the page itself, whatever the amount of
# ink. Clean 232-255; 'dark' (121-137) read as well as clean; 'very_dark' (about 70) lost 2/3.
DARK_BELOW = 100
# Edge strength falls with the light even when the photo is sharp, so blur is only judged on
# photos that are lit well (paper brightness from DIM_BELOW) and evenly (brightest / second
# darkest of 12 tiles below UNEVEN_FROM; clean photos <= 1.35, shadow + glare 1.65-2.08).
DIM_BELOW = 150
UNEVEN_FROM = 1.5
BLURRY_BELOW = 170.0  # Laplacian variance after a 3x3 median (clean 190-440, blurred 52-163)

_LAPLACIAN = ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1, offset=128)


@dataclass(frozen=True)
class Prepared:
    index: int  # 1-based, in upload order; records carry it as `page`
    data_url: str | None  # JPEG for the model; None if the upload is not an image
    size: tuple[int, int] | None = None  # (width, height) sent to the model
    warnings: list[str] = field(default_factory=list)
    brightness: float | None = None  # paper brightness, 0-255
    sharpness: float | None = None
    uneven: float | None = None  # brightest / second darkest tile; 1.0 = even light


def _percentile(img: Image.Image, q: float) -> int:
    hist = img.histogram()
    total, seen = sum(hist), 0
    for value, count in enumerate(hist):
        seen += count
        if seen >= q * total:
            return value
    return 255


def quality(img: Image.Image) -> tuple[float, float, float]:
    """(paper brightness 0-255, sharpness, uneven light) on a CHECK_SIDE grayscale copy.

    Sharpness is the variance of the Laplacian (edge strength) after a 3x3 median filter, so
    that sensor noise and JPEG artefacts do not pass for detail. Uneven light compares the paper
    brightness of the brightest of 4 x 3 tiles with the second darkest (one dark tile may be the
    table around the booklet).
    """
    gray = img.convert("L")
    gray.thumbnail((CHECK_SIDE, CHECK_SIDE), Image.Resampling.LANCZOS)
    paper = _percentile(gray, 0.95)
    w, h = gray.size
    tiles = sorted(
        _percentile(gray.crop((i * w // 4, j * h // 3, (i + 1) * w // 4, (j + 1) * h // 3)), 0.9)
        for i in range(4)
        for j in range(3)
    )
    uneven = tiles[-1] / max(tiles[1], 1)
    sharpness = ImageStat.Stat(gray.filter(ImageFilter.MedianFilter(3)).filter(_LAPLACIAN)).var[0]
    return float(paper), sharpness, uneven


def prepare(data: bytes, index: int, max_side: int | None = None) -> Prepared:
    """One uploaded photo -> JPEG data URL for the model + quality warnings."""
    try:
        with Image.open(io.BytesIO(data)) as raw:
            img = ImageOps.exif_transpose(raw).convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return Prepared(index, None, warnings=[f"not_an_image:{index}"])

    warnings = []
    if max(img.size) < SMALL_BELOW:
        warnings.append(f"photo_small:{index}")
    paper, sharpness, uneven = quality(img)
    if paper < DARK_BELOW:
        warnings.append(f"photo_dark:{index}")
    elif paper >= DIM_BELOW and uneven < UNEVEN_FROM and sharpness < BLURRY_BELOW:
        warnings.append(f"photo_blurry:{index}")

    side = max_side or MAX_SIDE
    img.thumbnail((side, side), Image.Resampling.LANCZOS)  # only ever shrinks
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=JPEG_QUALITY)  # no exif= : metadata is dropped
    url = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    return Prepared(index, url, img.size, warnings, paper, round(sharpness, 1), round(uneven, 2))
