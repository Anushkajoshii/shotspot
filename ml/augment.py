"""Training augmentations.

`basic` is a standard recipe for landmark retrieval: random crops at
different zooms, a little rotation and colour change, and occasional blur.
No horizontal flips: a mirrored building is a different-looking place.

Film-look augmentations (teal-orange grading, letterbox, grain, night) are
added in a separate milestone (ADR-002) so their effect can be measured on
its own in the ablation table.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

from ml import preprocess

Augment = Callable[[Image.Image, np.random.Generator], Image.Image]


def random_resized_crop(
    img: Image.Image, rng: np.random.Generator, scale=(0.45, 1.0), ratio=(3 / 4, 4 / 3)
) -> Image.Image:
    w, h = img.size
    area = w * h
    for _ in range(10):
        target = area * rng.uniform(*scale)
        aspect = np.exp(rng.uniform(np.log(ratio[0]), np.log(ratio[1])))
        cw, ch = round(float(np.sqrt(target * aspect))), round(float(np.sqrt(target / aspect)))
        if 0 < cw <= w and 0 < ch <= h:
            x, y = rng.integers(0, w - cw + 1), rng.integers(0, h - ch + 1)
            return img.crop((x, y, x + cw, y + ch))
    side = min(w, h)
    return img.crop(((w - side) // 2, (h - side) // 2, (w + side) // 2, (h + side) // 2))


def basic(img: Image.Image, rng: np.random.Generator) -> Image.Image:
    img = random_resized_crop(img, rng)
    if rng.random() < 0.3:
        img = img.rotate(rng.uniform(-8, 8), resample=Image.Resampling.BILINEAR)
    img = ImageEnhance.Brightness(img).enhance(rng.uniform(0.75, 1.25))
    img = ImageEnhance.Contrast(img).enhance(rng.uniform(0.75, 1.25))
    img = ImageEnhance.Color(img).enhance(rng.uniform(0.7, 1.3))
    if rng.random() < 0.15:
        img = img.filter(ImageFilter.GaussianBlur(radius=rng.uniform(0.3, 1.2)))
    return img


def none(img: Image.Image, rng: np.random.Generator) -> Image.Image:
    return img


AUGMENTS: dict[str, Augment] = {"none": none, "basic": basic}


def train_tensor(img: Image.Image, augment: Augment, rng: np.random.Generator) -> np.ndarray:
    """Augment, then resize straight to 224x224 and normalise like inference."""
    img = augment(img.convert("RGB"), rng)
    img = img.resize((preprocess.CROP, preprocess.CROP), Image.Resampling.BICUBIC)
    arr = np.asarray(img, dtype=np.float32) / 255.0
    return ((arr - preprocess.MEAN) / preprocess.STD).transpose(2, 0, 1)
