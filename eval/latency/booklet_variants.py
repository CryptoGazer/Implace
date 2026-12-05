"""Phone-like variants of the 12 booklet photos, for testing only (never used in production).

Each variant returns the bytes a pharmacist's phone could upload; the production pipeline
(services/api/booklet) then prepares and reads them exactly as it would a real upload.
The originals are clean 1920x1404 renders; real photos are taller, sharper or worse, so the
variants cover what changes in practice: resolution, orientation, angle, light, focus, compression.
Pillow only (no numpy), deterministic (fixed seeds), so every run sees the same pixels.
"""

from __future__ import annotations

import io
import random
from collections.abc import Callable
from pathlib import Path

from PIL import Image, ImageChops, ImageEnhance, ImageFilter

EXIF_ORIENTATION = 0x0112


def _jpeg(img: Image.Image, quality: int = 92, orientation: int | None = None) -> bytes:
    buf = io.BytesIO()
    kw = {}
    if orientation:
        exif = Image.Exif()
        exif[EXIF_ORIENTATION] = orientation
        kw["exif"] = exif
    img.convert("RGB").save(buf, format="JPEG", quality=quality, **kw)
    return buf.getvalue()


def _open(path: Path) -> Image.Image:
    return Image.open(path).convert("RGB")


def orig(path: Path) -> bytes:
    return path.read_bytes()


def phone_hires(path: Path) -> bytes:
    """A 12-MP phone file (4032 px wide): the resize path, upload size and latency."""
    img = _open(path)
    w, h = img.size
    return _jpeg(img.resize((4032, round(4032 * h / w)), Image.Resampling.LANCZOS), 92)


def exif_rotated(path: Path) -> bytes:
    """Pixels stored sideways plus EXIF orientation 6, as phones save portrait shots."""
    return _jpeg(_open(path).transpose(Image.Transpose.ROTATE_90), 92, orientation=6)


def sideways(path: Path) -> bytes:
    """Sideways pixels and no EXIF tag (e.g. a screenshot or a messenger re-encode)."""
    return _jpeg(_open(path).transpose(Image.Transpose.ROTATE_90), 92)


def upside_down(path: Path) -> bytes:
    return _jpeg(_open(path).transpose(Image.Transpose.ROTATE_180), 92)


def tilt(path: Path) -> bytes:
    """Booklet not square to the camera: 7 degrees (the model suite's 'rotated')."""
    img = _open(path).rotate(7, expand=True, fillcolor=(200, 200, 195), resample=Image.BICUBIC)
    return _jpeg(img, 90)


def perspective(path: Path) -> bytes:
    """Photo taken at an angle: the top of the booklet farther away (keystone)."""
    img = _open(path)
    w, h = img.size
    quad = (-0.10 * w, 0, 0, h, w, h, 1.10 * w, 0)  # source corners: UL, LL, LR, UR
    out = img.transform((w, h), Image.Transform.QUAD, quad, Image.BICUBIC, fillcolor=(90, 90, 90))
    return _jpeg(out, 90)


def small(path: Path) -> bytes:
    """Low resolution, 1000 px (the model suite's 'small')."""
    img = _open(path)
    img.thumbnail((1000, 1000), Image.Resampling.LANCZOS)
    return _jpeg(img, 85)


def blurry(path: Path) -> bytes:
    """Out of focus + strong compression (the model suite's 'blurry', scaled to 1920 px)."""
    return _jpeg(_open(path).filter(ImageFilter.GaussianBlur(1.7)), 35)


def shake(path: Path) -> bytes:
    """Hand shake: horizontal motion blur of about 9 px."""
    kernel = ImageFilter.Kernel((5, 5), [0] * 10 + [1] * 5 + [0] * 10, scale=5)
    return _jpeg(_open(path).filter(kernel).filter(kernel), 88)


def dark(path: Path) -> bytes:
    """Dim pharmacy corner (the model suite's 'dark')."""
    img = ImageEnhance.Brightness(_open(path)).enhance(0.55)
    return _jpeg(ImageEnhance.Contrast(img).enhance(0.75), 88)


def glare(path: Path) -> bytes:
    """Flash hotspot on the right page and a hand's shadow across the left."""
    img = _open(path)
    w, h = img.size
    spot = ImageChops.invert(Image.radial_gradient("L")).resize((int(0.45 * w), int(0.45 * w)))
    spot = spot.point(lambda v: int(v * 0.85))
    img.paste((255, 255, 255), (int(0.55 * w), int(0.05 * h)), spot)
    shade = Image.linear_gradient("L").rotate(90).resize((w, h)).point(lambda v: 110 + v * 145 // 255)
    return _jpeg(ImageChops.multiply(img, Image.merge("RGB", [shade] * 3)), 88)


def very_dark(path: Path) -> bytes:
    """Evening light, no flash: darker, flatter and grainier than 'dark'."""
    img = ImageEnhance.Contrast(ImageEnhance.Brightness(_open(path)).enhance(0.3)).enhance(0.6)
    random.seed(11)
    grain = Image.effect_noise(img.size, 12).convert("RGB")
    return _jpeg(ImageChops.add(img, grain, scale=1.0, offset=-128), 85)


def flash(path: Path) -> bytes:
    """Flash reflected by a glossy sticker: an opaque white spot on the right page."""
    img = _open(path)
    w, h = img.size
    d = int(0.32 * w)
    spot = ImageChops.invert(Image.radial_gradient("L")).resize((d, d))
    spot = spot.point(lambda v: 255 if v > 150 else int(v * 255 / 150))  # solid core, soft edge
    img.paste((255, 255, 255), (int(0.6 * w), int(0.25 * h)), spot)
    return _jpeg(img, 90)


def jpeg_heavy(path: Path) -> bytes:
    """Forwarded through a messenger several times: heavy JPEG artefacts."""
    img = _open(path)
    img.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    return _jpeg(img, 12)


def noise(path: Path) -> bytes:
    """Low-light sensor noise."""
    img = _open(path)
    random.seed(7)
    grain = Image.effect_noise(img.size, 28).convert("RGB")
    return _jpeg(ImageChops.add(img, grain, scale=1.0, offset=-128), 88)


VARIANTS: dict[str, Callable[[Path], bytes]] = {
    "orig": orig,
    "phone_hires": phone_hires,
    "exif_rotated": exif_rotated,
    "sideways": sideways,
    "upside_down": upside_down,
    "tilt": tilt,
    "perspective": perspective,
    "small": small,
    "blurry": blurry,
    "shake": shake,
    "dark": dark,
    "very_dark": very_dark,
    "glare": glare,
    "flash": flash,
    "jpeg_heavy": jpeg_heavy,
    "noise": noise,
}
