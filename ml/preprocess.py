"""Image preprocessing for the embedding model, using only Pillow and NumPy.

This matches the Hugging Face DINOv2 processor exactly (resize the short side
to 256 with bicubic, centre-crop 224, scale to 0-1, normalise with ImageNet
mean and std), so the API doesn't need PyTorch or transformers. A test checks
that embeddings made this way match the original to more than 99.9%.
"""

from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageOps

RESIZE_SHORT_SIDE = 256
CROP = 224
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

# Refuse absurdly large images before decoding them (decompression bombs).
MAX_PIXELS = 40_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class BadImageError(ValueError):
    """The upload isn't a usable photo."""


def open_image(data: bytes) -> Image.Image:
    """Decode uploaded bytes into an upright RGB image, or raise BadImageError."""
    try:
        with Image.open(io.BytesIO(data)) as probe:
            probe.verify()  # cheap integrity check without decoding pixels
        img = Image.open(io.BytesIO(data))
        if img.format not in {"JPEG", "PNG", "WEBP", "MPO"}:
            raise BadImageError(f"Unsupported image type: {img.format}")
        if img.width * img.height > MAX_PIXELS:
            raise BadImageError("Image is too large")
        img = ImageOps.exif_transpose(img)
        return img.convert("RGB")
    except BadImageError:
        raise
    except (Image.DecompressionBombError, OSError, SyntaxError, ValueError) as err:
        raise BadImageError("Not a readable image") from err


def to_tensor(img: Image.Image) -> np.ndarray:
    """RGB image -> float32 array of shape (3, 224, 224), normalised."""
    w, h = img.size
    # Same rule as Hugging Face: short side -> 256, long side truncated (not rounded).
    if w <= h:
        new_w, new_h = RESIZE_SHORT_SIDE, int(RESIZE_SHORT_SIDE * h / w)
    else:
        new_w, new_h = int(RESIZE_SHORT_SIDE * w / h), RESIZE_SHORT_SIDE
    img = img.resize((new_w, new_h), Image.Resampling.BICUBIC)
    left, top = (new_w - CROP) // 2, (new_h - CROP) // 2
    img = img.crop((left, top, left + CROP, top + CROP))
    arr = np.asarray(img, dtype=np.float32) / 255.0
    arr = (arr - MEAN) / STD
    return arr.transpose(2, 0, 1)


def batch(images: list[Image.Image]) -> np.ndarray:
    return np.stack([to_tensor(im) for im in images]).astype(np.float32)
