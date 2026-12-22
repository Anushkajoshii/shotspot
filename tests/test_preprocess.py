import io

import numpy as np
import pytest
from PIL import Image

from ml import preprocess
from ml.preprocess import BadImageError, is_blank, open_image, to_tensor


def encoded(img, fmt="JPEG", **kw):
    buf = io.BytesIO()
    img.save(buf, fmt, **kw)
    return buf.getvalue()


def test_output_shape_and_normalisation():
    arr = to_tensor(Image.new("RGB", (640, 480), (124, 116, 104)))  # ~ImageNet mean colour
    assert arr.shape == (3, 224, 224)
    assert np.abs(arr).max() < 0.05


def test_rejects_non_images_and_unsupported_types():
    with pytest.raises(BadImageError):
        open_image(b"not an image")
    with pytest.raises(BadImageError):
        open_image(encoded(Image.new("RGB", (10, 10)), "GIF"))


def test_rejects_decompression_bombs(monkeypatch):
    monkeypatch.setattr(preprocess, "MAX_PIXELS", 10_000)
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 10_000)
    with pytest.raises(BadImageError):
        open_image(encoded(Image.new("RGB", (300, 300))))


def test_phone_photos_are_turned_upright():
    img = Image.new("RGB", (40, 20))
    exif = img.getexif()
    exif[0x0112] = 6  # "rotate 90°" as phones write it
    out = open_image(encoded(img, exif=exif))
    assert out.size == (20, 40)


def test_png_with_transparency_becomes_rgb():
    out = open_image(encoded(Image.new("RGBA", (30, 30), (255, 0, 0, 0)), "PNG"))
    assert out.mode == "RGB"


def test_a_very_thin_image_is_not_blown_up(monkeypatch):
    """1 x 4000 pixels used to become 256 x 1,024,000."""
    seen = []
    real = Image.Image.resize

    def resize(self, size, *a, **kw):
        seen.append(size[0] * size[1])
        return real(self, size, *a, **kw)

    monkeypatch.setattr(Image.Image, "resize", resize)
    for size in ((1, 4000), (4000, 1), (3, 40), (5000, 900)):
        assert to_tensor(Image.new("RGB", size)).shape == (3, 224, 224)
    assert max(seen) <= 256 * 1024


def test_a_long_strip_keeps_its_middle():
    strip = Image.new("RGB", (1000, 100), (0, 0, 0))
    strip.paste((255, 255, 255), (450, 0, 550, 100))
    assert to_tensor(strip)[0].min() > 1.5  # white all over


def test_flat_colours_are_blank_and_dark_photos_are_not():
    assert is_blank(Image.new("RGB", (300, 200), (0, 0, 0)))
    noise = np.random.default_rng(0).integers(0, 4, (200, 300, 3), dtype=np.uint8)
    assert is_blank(Image.fromarray(noise))  # a covered lens
    night = Image.linear_gradient("L").point(lambda v: v // 25).convert("RGB")
    assert not is_blank(night)
