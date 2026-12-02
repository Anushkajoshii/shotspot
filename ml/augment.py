"""Training augmentations.

`basic` is a standard recipe for landmark retrieval: random crops at
different zooms, a little rotation and colour change, and occasional blur.
No horizontal flips: a mirrored building is a different-looking place.

`film` adds random film-style treatments (ml/film_augment.py, ADR-002):
colour grades, cinema letterboxes, reel layouts, subtitles, grain, blur and
JPEG re-compression. Comparing `basic` and `film` runs measures their effect.

`people` adds a person standing in front on some photos, because real
uploads are often selfies or friends posing at a spot.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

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


FILM_PROBABILITY = 0.6


def film(img: Image.Image, rng: np.random.Generator) -> Image.Image:
    """`basic`, plus a random film-style treatment on 60% of photos (ADR-002)."""
    from ml.film_augment import film_look

    img = basic(img, rng)
    return film_look(img, rng) if rng.random() < FILM_PROBABILITY else img


PERSON_PROBABILITY = 0.35


def person_in_front(img: Image.Image, rng: np.random.Generator) -> Image.Image:
    """A person-shaped figure (head and body) standing in front of the place.

    Testers upload selfies and photos of friends at a spot. The model must
    learn that a person in the frame says nothing about where it is.
    """
    img = img.copy()
    w, h = img.size
    d = ImageDraw.Draw(img)
    cx = w * rng.uniform(0.25, 0.75)  # off-centre as often as centred
    bw = w * rng.uniform(0.22, 0.5)  # body width
    top = h * rng.uniform(0.3, 0.6)  # where the head starts
    head = min(bw * 0.45, h * 0.25)  # panoramas: keep the figure inside the frame
    skin = tuple(int(c) for c in rng.uniform([90, 60, 40], [230, 190, 160]))
    cloth = tuple(int(c) for c in rng.integers(0, 256, 3))
    d.ellipse((cx - head / 2, top, cx + head / 2, top + head * 1.25), fill=skin)
    d.rounded_rectangle(
        (cx - bw / 2, top + head * 1.15, cx + bw / 2, h + 10), radius=int(bw / 4), fill=cloth
    )
    return img


def people(img: Image.Image, rng: np.random.Generator) -> Image.Image:
    """`film`, plus a person in front on 35% of photos (selfies at a spot)."""
    img = film(img, rng)
    return person_in_front(img, rng) if rng.random() < PERSON_PROBABILITY else img


AUGMENTS: dict[str, Augment] = {"none": none, "basic": basic, "film": film, "people": people}


def train_tensor(img: Image.Image, augment: Augment, rng: np.random.Generator) -> np.ndarray:
    """Augment, then resize straight to 224x224 and normalise like inference."""
    img = augment(img.convert("RGB"), rng)
    img = img.resize((preprocess.CROP, preprocess.CROP), Image.Resampling.BICUBIC)
    arr = np.asarray(img, dtype=np.float32) / 255.0
    return ((arr - preprocess.MEAN) / preprocess.STD).transpose(2, 0, 1)
