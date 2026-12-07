"""Extra training photos from Google Landmarks v2 (data_pipeline/gldv2.py).

GLDv2 landmarks become extra TRAIN-only classes: more kinds of buildings,
light and camera, so the embedding learns "same place" better. Our own
places stay the only thing we evaluate and answer for.

Leakage: GLDv2 is built from Wikimedia Commons, as our reference photos
are, so a landmark there can be one of our places (often the same files).
Training on it would let the model see VAL / TEST / "unknown" places and
inflate the results. So any landmark whose Commons category matches one of
our places (its category, its name, "Name, City" or "Name (City)") is left
out, and so is any single photo that is a near-duplicate of one of ours.
"""

from __future__ import annotations

import csv
import json
import random
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path
from urllib.parse import unquote

from data_pipeline.config import RAW_DIR, ROOT
from ml.datasets import DHASH_NEAR_DUPLICATE_BITS, Row, dhash, hamming

GLD_DIR = RAW_DIR / "gldv2"
PREFIX = "gld:"


def category_key(text: str) -> str:
    """'http://commons.wikimedia.org/wiki/Category:Taj_Mahal' -> 'taj mahal'."""
    name = unquote(text).rsplit("Category:", 1)[-1]
    return " ".join(name.replace("_", " ").lower().split())


def our_keys(places: Iterable[dict]) -> set[str]:
    keys = set()
    for p in places:
        name, city = p.get("name") or "", p.get("city") or ""
        for c in (p.get("commons_category"), name, f"{name}, {city}", f"{name} ({city})"):
            if c:
                keys.add(category_key(c))
    return keys


def gldv2_rows(
    places: Iterable[dict],
    gld_dir: Path = GLD_DIR,
    min_photos: int = 4,
    max_photos: int = 40_000,
    our_hashes: Sequence[int] = (),
    seed: int = 7,
) -> tuple[list[Row], dict[str, int]]:
    """Train rows for GLDv2 landmarks that are not our places."""
    ours = our_keys(places)
    cats = {}
    with (gld_dir / "categories.csv").open() as f:
        for r in csv.DictReader(f):
            cats[int(r["landmark_id"])] = category_key(r["category"])
    photos = [json.loads(line) for line in (gld_dir / "photos.jsonl").open()]
    report: Counter[str] = Counter(photos_read=len(photos))

    by_lm: dict[int, list[dict]] = defaultdict(list)
    for p in photos:
        if cats.get(p["landmark_id"], "") in ours:
            report["dropped: landmark is one of our places"] += 1
            continue
        by_lm[p["landmark_id"]].append(p)

    if our_hashes:
        for lm in list(by_lm):
            kept = []
            for p in by_lm[lm]:
                h = dhash(gld_dir / p["path"])
                if any(hamming(h, o) <= DHASH_NEAR_DUPLICATE_BITS for o in our_hashes):
                    report["dropped: near-duplicate of our photo"] += 1
                else:
                    kept.append(p)
            by_lm[lm] = kept

    lms = sorted(lm for lm, ps in by_lm.items() if len(ps) >= min_photos)
    random.Random(seed).shuffle(lms)  # which landmarks fit under the cap: fixed, not biased
    rows: list[Row] = []
    for lm in lms:
        if len(rows) + len(by_lm[lm]) > max_photos:
            break
        for p in by_lm[lm]:
            path = (gld_dir / p["path"]).relative_to(ROOT)
            rows.append(Row(-int(p["id"][:13], 16), f"{PREFIX}{lm}", "train", "train", str(path)))
    report["landmarks"] = len({r.place_key for r in rows})
    report["photos"] = len(rows)
    return rows, dict(report)
