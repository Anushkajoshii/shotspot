import io

import numpy as np
import pytest
from PIL import Image

from ml import preprocess
from ml.preprocess import BadImageError, open_image, to_tensor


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
