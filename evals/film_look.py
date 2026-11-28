"""A simulated film look, for testing when real film frames aren't available.

Real film frames are the true test, but they take time to collect by hand
and can't be downloaded (ADR-011). Until we have enough, we also test on
held-out site photos given a fixed "film treatment":

  * day look:   teal-orange grade, punchy contrast, 2.39:1 letterbox, grain, vignette
  * night look: dark blue grade, lifted blacks, letterbox, heavier grain, slight blur

Each test photo gets one look, chosen by its ID, so the set never changes.

Important: these settings are **fixed** and kept separate from the random
training augmentations (Part 5). Even so, a model trained with film-style
augmentations will find this easier than real frames. Real frames remain the
final proof, and results always report them in their own column.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps

from ml.datasets import stable_fraction

LETTERBOX_RATIO = 2.39  # cinemascope picture inside a 16:9 frame
FRAME_RATIO = 16 / 9


def _luminance(a: np.ndarray) -> np.ndarray:
    return 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]


def grade_teal_orange(a: np.ndarray, strength: float = 1.0) -> np.ndarray:
    """Shadows lean teal, highlights lean orange, with an S-curve for contrast."""
    lum = _luminance(a)[..., None]
    highlights = lum**2
    shadows = (1 - lum) ** 2
    a = a + strength * (
        highlights * np.array([0.10, 0.03, -0.09]) + shadows * np.array([-0.07, 0.02, 0.08])
    )
    a = np.clip(a, 0, 1)
    a = a + 0.35 * (a - 0.5) * (1 - np.abs(2 * a - 1))  # gentle S-curve
    lum = _luminance(a)[..., None]
    return np.clip(lum + 1.15 * (a - lum), 0, 1)  # a little more saturation


def grade_night(a: np.ndarray) -> np.ndarray:
    """Dark, blue, low-saturation night grade with lifted blacks."""
    lum = _luminance(a)[..., None]
    a = lum + 0.55 * (a - lum)
    a = a**1.6 * 0.55
    a = a * np.array([0.80, 0.92, 1.18])
    return np.clip(a + 0.03, 0, 1)


def letterbox(img: Image.Image) -> Image.Image:
    """Crop to 2.39:1 and put black bars above and below, inside a 16:9 frame."""
    w, h = img.size
    target_h = round(w / LETTERBOX_RATIO)
    if target_h < h:
        top = (h - target_h) // 2
        img = img.crop((0, top, w, top + target_h))
    else:
        target_w = round(h * LETTERBOX_RATIO)
        left = (w - target_w) // 2
        img = img.crop((left, 0, left + target_w, h))
    w, h = img.size
    frame_h = round(w / FRAME_RATIO)
    canvas = Image.new("RGB", (w, frame_h), (0, 0, 0))
    canvas.paste(img, (0, (frame_h - h) // 2))
    return canvas


def add_grain(a: np.ndarray, sigma: float, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return np.clip(a + rng.normal(0, sigma, a.shape[:2])[..., None], 0, 1)


def add_vignette(a: np.ndarray, amount: float = 0.35) -> np.ndarray:
    h, w = a.shape[:2]
    y, x = np.ogrid[-1 : 1 : h * 1j, -1 : 1 : w * 1j]
    mask = 1 - amount * np.clip((x**2 + y**2) / 2, 0, 1)
    return a * mask[..., None]


def look_for(image_id: str) -> str:
    return "night" if stable_fraction(image_id, salt="film-look") < 0.3 else "day"


def apply_film_look(img: Image.Image, look: str, seed: int = 0) -> Image.Image:
    img = ImageOps.exif_transpose(img).convert("RGB")
    a = np.asarray(img, dtype=np.float32) / 255.0
    if look == "night":
        a = grade_night(a)
        a = add_grain(a, 0.045, seed)
    else:
        a = grade_teal_orange(a)
        a = add_grain(a, 0.025, seed)
    a = add_vignette(a)
    out = Image.fromarray((a * 255).astype(np.uint8))
    if look == "night":
        out = out.filter(ImageFilter.GaussianBlur(radius=1.2))
    return letterbox(out)


def make_film_look_copy(src: Path, dest: Path, image_id: str) -> Path:
    """Write a film-look copy of src to dest (skipped if it already exists)."""
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    seed = int(stable_fraction(image_id, salt="grain") * 2**31)
    with Image.open(src) as img:
        apply_film_look(img, look_for(image_id), seed).save(dest, quality=90)
    return dest
