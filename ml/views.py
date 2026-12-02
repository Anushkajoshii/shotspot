"""Look at the whole picture, not just its middle.

The model sees a 224 x 224 square. The old preprocessing scaled the short
side to 256 and kept only the centre square, so:

- a film frame (2.39:1, often with black letterbox bars) lost about 60% of
  its width and kept the bars;
- a skyline or beach panorama kept only its middle;
- a selfie kept mostly the person, and the place behind them was cut off.

Now a query is first trimmed of black bars, then looked at as up to three
overlapping squares that together cover the whole picture: left / centre /
right for wide pictures, top / centre / bottom for tall ones. Each view is
searched and the results are fused: a place scores its best view, so the
scenery beside or above a person still counts.

Reference photos in the index keep the centre square, which is what the model
was trained on; only queries get extra views.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence

import numpy as np
from PIL import Image

from ml.index import PlaceHit

DARK = 24  # mean brightness (0-255) of a "black" bar row or column
MIN_KEEP = 0.4  # never trim away more than 60% of a side
WIDE = 1.25  # width / height above which left and right views are added
TALL = 0.8  # width / height below which top and bottom views are added


def trim_borders(img: Image.Image) -> Image.Image:
    """Cut black letterbox or pillarbox bars from the edges."""
    grey = np.asarray(img.convert("L"), dtype=np.float32)
    h, w = grey.shape
    rows = grey.mean(axis=1) > DARK
    cols = grey.mean(axis=0) > DARK
    if not rows.any() or not cols.any():
        return img  # a dark photo, not bars
    top, bottom = int(np.argmax(rows)), int(h - np.argmax(rows[::-1]))
    left, right = int(np.argmax(cols)), int(w - np.argmax(cols[::-1]))
    if (bottom - top) < MIN_KEEP * h or (right - left) < MIN_KEEP * w:
        return img
    if (top, bottom, left, right) == (0, h, 0, w):
        return img
    return img.crop((left, top, right, bottom))


def views(img: Image.Image) -> list[Image.Image]:
    """The trimmed picture, plus side squares when it's much wider or taller."""
    img = trim_borders(img)
    w, h = img.size
    out = [img]  # preprocessing centre-crops this one, as before
    if w / h >= WIDE:
        out += [img.crop((0, 0, h, h)), img.crop((w - h, 0, w, h))]
    elif w / h <= TALL:
        out += [img.crop((0, 0, w, w)), img.crop((0, h - w, w, h))]
    return out


def fuse(per_view: Sequence[Sequence[PlaceHit]]) -> list[PlaceHit]:
    """One ranking from several views: each place keeps its best view."""
    best: dict[str, PlaceHit] = {}
    for hits in per_view:
        for h in hits:
            old = best.get(h.place_key)
            if old is None or h.score > old.score:
                best[h.place_key] = PlaceHit(h.place_key, h.score, h.photo_id, h.votes)
            elif h.votes > old.votes:
                old.votes = h.votes
    return sorted(best.values(), key=lambda h: -h.score)


# ---- Stacked film collages ----------------------------------------------------
#
# People share film scenes as a tall image of several frames stacked on top of
# each other (one with the place, others with faces or feet). Searched whole,
# the mix matches nothing. split_panels finds the hard horizontal cuts between
# frames, so each frame can be searched on its own.

CUT_MIN = 15.0  # mean brightness jump across a row at a cut (0-255)
CUT_OVER_MEDIAN = 4.0  # and this many times the photo's typical row-to-row change
MIN_PANEL = 0.1  # each frame at least 10% of the height
MIN_PANEL_RATIO = 1.2  # frames are wide (width / height)
MIN_TALL = 1.1  # the whole picture is taller than wide
MAX_UNEVEN = 1.5  # collage frames are about the same height (tallest / shortest)


def split_panels(img: Image.Image) -> list[Image.Image]:
    """The frames of a stacked collage, top to bottom; [] for an ordinary picture."""
    w, h = img.size
    if h < MIN_TALL * w or h < 200:
        return []
    grey = np.asarray(img.convert("L"), dtype=np.float32)
    jump = np.abs(np.diff(grey, axis=0)).mean(axis=1)
    strong = np.flatnonzero(jump > max(CUT_MIN, CUT_OVER_MEDIAN * float(np.median(jump))))
    cuts: list[int] = []
    for row in strong:  # neighbouring rows are one cut
        if cuts and row - cuts[-1] <= 3:
            continue
        cuts.append(int(row) + 1)
    bounds = [0, *cuts, h]
    panels = [(a, b) for a, b in itertools.pairwise(bounds)]
    if len(panels) < 3:
        return []
    if any(b - a < MIN_PANEL * h or w / (b - a) < MIN_PANEL_RATIO for a, b in panels):
        return []
    heights = [b - a for a, b in panels]
    if max(heights) > MAX_UNEVEN * min(heights):
        return []
    return [img.crop((0, a, w, b)) for a, b in panels]
