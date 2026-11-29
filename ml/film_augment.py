"""Film-look training augmentations (ADR-002).

User uploads are often film frames or reel screenshots: colour-graded,
letterboxed, grainy, sometimes with subtitles, often re-compressed. Our
reference photos are plain tourist snaps. These augmentations make training
photos look like what users will actually upload, at random.

Kept independent of the fixed "simulated film look" used for testing
(evals/film_look.py): separate code, random settings, and many more kinds of
change (several grades, five frame shapes, reel layouts, subtitles, JPEG).
That limits how much a model can "learn the test". Real film frames remain
the final proof.
"""

from __future__ import annotations

import io

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

LETTERBOX_RATIOS = (1.85, 2.0, 2.35, 2.39, 2.76)


# ---- colour grades (all work on float RGB arrays in 0..1) ----------------------


def _lum(a: np.ndarray) -> np.ndarray:
    return (0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2])[..., None]


def _saturate(a: np.ndarray, amount: float) -> np.ndarray:
    lum = _lum(a)
    return lum + amount * (a - lum)


def split_tone(a: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Shadows and highlights pushed towards two different tints (teal-orange family)."""
    strength = rng.uniform(0.3, 1.0)
    shadow = np.array([rng.uniform(-0.10, 0.0), rng.uniform(0.0, 0.05), rng.uniform(0.04, 0.12)])
    highlight = np.array(
        [rng.uniform(0.04, 0.12), rng.uniform(0.0, 0.06), rng.uniform(-0.12, -0.02)]
    )
    lum = _lum(a)
    a = a + strength * ((1 - lum) ** 2 * shadow + lum**2 * highlight)
    contrast = rng.uniform(1.0, 1.35)
    return _saturate((a - 0.5) * contrast + 0.5, rng.uniform(0.9, 1.3))


def bleach_bypass(a: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Low saturation, high contrast, silvery look."""
    a = _saturate(a, rng.uniform(0.25, 0.6))
    return (a - 0.5) * rng.uniform(1.2, 1.5) + 0.5


def warm_vintage(a: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Faded, warm, lifted blacks."""
    a = a * np.array([1.0, rng.uniform(0.9, 0.97), rng.uniform(0.75, 0.9)])
    lift = rng.uniform(0.04, 0.12)
    return lift + (1 - lift) * _saturate(a, rng.uniform(0.6, 0.9))


def cool_night(a: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Dark and blue, as in night scenes or day-for-night grading."""
    a = _saturate(a, rng.uniform(0.3, 0.7)) ** rng.uniform(1.3, 2.0)
    a = (
        a
        * rng.uniform(0.35, 0.7)
        * np.array([rng.uniform(0.7, 0.85), rng.uniform(0.85, 0.95), 1.15])
    )
    return a + rng.uniform(0.0, 0.04)


GRADES = (split_tone, bleach_bypass, warm_vintage, cool_night)


# ---- frames, texture, overlays --------------------------------------------------


def letterbox(img: Image.Image, rng: np.random.Generator) -> Image.Image:
    """Crop to a cinema ratio and add black bars to fill a 16:9 or 4:3 frame."""
    ratio = float(rng.choice(LETTERBOX_RATIOS))
    w, h = img.size
    if w / h < ratio:
        new_h = max(1, round(w / ratio))
        top = int(rng.integers(0, h - new_h + 1))
        img = img.crop((0, top, w, top + new_h))
    frame_ratio = 16 / 9 if rng.random() < 0.8 else 4 / 3
    w, h = img.size
    frame_h = max(h, round(w / frame_ratio))
    canvas = Image.new("RGB", (w, frame_h), (0, 0, 0))
    canvas.paste(img, (0, (frame_h - h) // 2))
    return canvas


def reel_layout(img: Image.Image, rng: np.random.Generator) -> Image.Image:
    """A vertical 9:16 'reel' screenshot: the photo in the middle, blurred fill around it."""
    w, h = img.size
    canvas_w = w
    canvas_h = round(w * 16 / 9)
    bg = img.resize((canvas_w, canvas_h), Image.Resampling.BILINEAR).filter(
        ImageFilter.GaussianBlur(radius=rng.uniform(12, 30))
    )
    bg = Image.fromarray(
        (np.asarray(bg, dtype=np.float32) * rng.uniform(0.4, 0.8)).astype(np.uint8)
    )
    scale = rng.uniform(0.85, 1.0)
    fg = img.resize((round(w * scale), round(h * scale)), Image.Resampling.BILINEAR)
    x = (canvas_w - fg.width) // 2
    y = int(canvas_h * rng.uniform(0.25, 0.4)) - fg.height // 2
    bg.paste(fg, (x, max(0, y)))
    return bg


def subtitles(img: Image.Image, rng: np.random.Generator) -> Image.Image:
    """White, text-like strokes near the bottom, like burned-in subtitles."""
    img = img.copy()
    draw = ImageDraw.Draw(img)
    w, h = img.size
    lines = int(rng.integers(1, 3))
    size = max(6, int(h * rng.uniform(0.035, 0.06)))
    y = int(h * rng.uniform(0.78, 0.86))
    for _ in range(lines):
        width = int(w * rng.uniform(0.3, 0.75))
        x = (w - width) // 2
        cx = x
        while cx < x + width:
            word = int(size * rng.uniform(1.2, 4.0))
            draw.rounded_rectangle(
                (cx, y, min(cx + word, x + width), y + size),
                radius=size // 4,
                fill=(245, 245, 235),
                outline=(0, 0, 0),
                width=1,
            )
            cx += word + size // 2
        y += int(size * 1.4)
    return img


def grain_vignette_blur(a: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    h, w = a.shape[:2]
    if rng.random() < 0.7:
        a = a + rng.normal(0, rng.uniform(0.01, 0.05), (h, w))[..., None]
    if rng.random() < 0.6:
        y, x = np.ogrid[-1 : 1 : h * 1j, -1 : 1 : w * 1j]
        a = a * (1 - rng.uniform(0.15, 0.55) * np.clip((x**2 + y**2) / 2, 0, 1))[..., None]
    return np.clip(a, 0, 1)


def blur(img: Image.Image, rng: np.random.Generator) -> Image.Image:
    if rng.random() < 0.5:
        return img.filter(ImageFilter.GaussianBlur(radius=rng.uniform(0.5, 1.8)))
    # Short horizontal motion blur, as in a camera pan.
    k = int(rng.choice((3, 5)))  # Pillow kernels must be 3x3 or 5x5
    kernel = [0] * (k * k)
    for i in range(k):
        kernel[(k // 2) * k + i] = 1
    return img.filter(ImageFilter.Kernel((k, k), kernel, scale=k))


def jpeg(img: Image.Image, rng: np.random.Generator) -> Image.Image:
    """Re-compress, as screenshots and forwarded images are."""
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=int(rng.integers(35, 90)))
    buf.seek(0)
    with Image.open(buf) as out:
        return out.convert("RGB")


def film_look(img: Image.Image, rng: np.random.Generator) -> Image.Image:
    """One random film-style treatment. Every step is optional."""
    img = img.convert("RGB")
    if rng.random() < 0.85:
        grade = GRADES[int(rng.integers(len(GRADES)))]
        a = grade(np.asarray(img, dtype=np.float32) / 255.0, rng)
        a = grain_vignette_blur(np.clip(a, 0, 1), rng)
        img = Image.fromarray((a * 255).astype(np.uint8))
    if rng.random() < 0.25:
        img = blur(img, rng)
    if rng.random() < 0.15:
        img = subtitles(img, rng)
    frame = rng.random()
    if frame < 0.4:
        img = letterbox(img, rng)
    elif frame < 0.55:
        img = reel_layout(img, rng)
    if rng.random() < 0.4:
        img = jpeg(img, rng)
    return img
