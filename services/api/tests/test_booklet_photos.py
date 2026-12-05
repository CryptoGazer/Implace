"""Booklet photo preparation (Pasha): orientation, size, metadata, quality warnings. No model."""

import base64
import io

from PIL import Image, ImageDraw, ImageFilter

from booklet.photos import MAX_SIDE, prepare

EXIF_ORIENTATION, EXIF_MAKE, EXIF_DATETIME = 0x0112, 0x010F, 0x0132


def page(size: tuple[int, int] = (1800, 1300)) -> Image.Image:
    """A booklet-like page: ruled table lines and short dark pen strokes."""
    img = Image.new("RGB", size, (235, 232, 225))
    draw = ImageDraw.Draw(img)
    w, h = size
    for y in range(80, h - 80, 60):
        draw.line([(60, y), (w - 60, y)], fill=(40, 40, 60), width=2)
    for y in range(100, h - 100, 60):
        for x in range(60, w - 80, 23):
            draw.line([(x, y), (x + 9, y + 25)], fill=(20, 30, 90), width=3)
    return img


def jpeg(img: Image.Image, exif: Image.Exif | None = None) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92, **({"exif": exif} if exif else {}))
    return buf.getvalue()


def sent(prep) -> Image.Image:
    """The image as the vision model receives it."""
    return Image.open(io.BytesIO(base64.b64decode(prep.data_url.split(",", 1)[1])))


def test_clean_photo_is_sent_as_jpeg_without_warnings() -> None:
    p = prepare(jpeg(page()), 1)
    assert p.warnings == [] and p.data_url.startswith("data:image/jpeg;base64,")
    assert max(sent(p).size) == MAX_SIDE


def test_phone_photo_is_shrunk_keeping_its_shape() -> None:
    p = prepare(jpeg(page((2400, 1800))), 1)
    w, h = sent(p).size
    assert max(w, h) == MAX_SIDE and abs(w / h - 2400 / 1800) < 0.01


def test_exif_orientation_is_applied_and_metadata_is_dropped() -> None:
    # Phones store a shot as sideways pixels plus an orientation tag, and add device and time.
    exif = Image.Exif()
    exif[EXIF_ORIENTATION] = 6
    exif[EXIF_MAKE] = "PhoneMaker"
    exif[EXIF_DATETIME] = "2026:12:05 09:00:00"
    stored = page().transpose(Image.Transpose.ROTATE_90)  # 1300 x 1800 pixels
    p = prepare(jpeg(stored, exif), 2)
    img = sent(p)
    assert img.width > img.height  # upright again, as the pharmacist saw it
    assert dict(img.getexif()) == {}  # no orientation, device or time reaches the model


def test_not_an_image_is_skipped_with_a_warning() -> None:
    p = prepare(b"%PDF-1.7 not a photo", 3)
    assert p.data_url is None and p.warnings == ["not_an_image:3"]


def test_png_with_transparency_is_converted() -> None:
    buf = io.BytesIO()
    page().convert("RGBA").save(buf, format="PNG")
    p = prepare(buf.getvalue(), 1)
    assert p.data_url and sent(p).mode == "RGB"


def test_small_dark_and_blurry_photos_get_warnings() -> None:
    assert prepare(jpeg(page((900, 650))), 1).warnings == ["photo_small:1"]
    dark = page().point(lambda v: int(v * 0.35))
    assert prepare(jpeg(dark), 2).warnings == ["photo_dark:2"]  # not also "blurry"
    blurred = page().filter(ImageFilter.GaussianBlur(5))
    assert prepare(jpeg(blurred), 3).warnings == ["photo_blurry:3"]


def test_dim_or_shadowed_but_sharp_photos_get_no_warning() -> None:
    # Weak light weakens edges without blurring them; the model read such photos as well as
    # clean ones (eval/latency/booklet_results.md), so a warning would only teach to ignore it.
    dim = page().point(lambda v: int(v * 0.6))
    assert prepare(jpeg(dim), 1).warnings == []
    img = page()
    shade = Image.linear_gradient("L").rotate(90).resize(img.size)
    shade = shade.point(lambda v: 100 + v * 155 // 255)
    shadowed = Image.composite(img, Image.new("RGB", img.size), shade)  # left half in shadow
    p = prepare(jpeg(shadowed), 2)
    assert p.warnings == [] and p.uneven >= 1.5
