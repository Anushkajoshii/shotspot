"""Train / val / test / unknown splits, made by place so nothing leaks.

The rule interviewers check: **no place in the test set may have photos in
training.** So we split places, not photos:

    train   (65%)  photos used to fine-tune the model, and indexed
    val     (15%)  for choosing settings and the abstain threshold
    test    (15%)  for the final numbers
    unknown  (5%)  never indexed: the model should answer "not a known spot"

For val and test places, up to 4 photos per place (never more than half)
become queries and the rest go into the index (the "gallery"), so the right
answer is always findable.

Two more leaks are closed:
  * A Commons photo filed under two places is dropped (we can't know which
    place is the right answer).
  * A query that is a near-duplicate of one of its own gallery photos (same
    photo re-uploaded, or a crop) is moved to the gallery, so it can't make
    the scores look better than they are.

Run it:  uv run python -m ml.datasets
Output:  data/processed/splits.csv
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import logging
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

from data_pipeline.config import PROCESSED_DIR, ROOT
from data_pipeline.io import read_jsonl

log = logging.getLogger(__name__)

SPLITS_CSV = PROCESSED_DIR / "splits.csv"
SPLIT_SHARES = (("train", 0.65), ("val", 0.15), ("test", 0.15), ("unknown", 0.05))
ROLES = ("train", "gallery", "query")
DHASH_NEAR_DUPLICATE_BITS = 6


@dataclass(frozen=True)
class Row:
    photo_id: int
    place_key: str
    split: str  # train | val | test | unknown
    role: str  # train | gallery | query
    path: str


def stable_fraction(text: str, salt: str = "shotspot-v1") -> float:
    """A number in [0, 1) that is always the same for the same text."""
    digest = hashlib.sha256(f"{salt}:{text}".encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


def split_for_place(place_key: str, n_photos: int) -> str:
    """Places with a single photo can't give a query and a gallery, so they train."""
    if n_photos < 2:
        return "train"
    x = stable_fraction(place_key)
    edge = 0.0
    for name, share in SPLIT_SHARES:
        edge += share
        if x < edge:
            return name
    return SPLIT_SHARES[-1][0]


def dhash(path: Path, size: int = 8) -> int:
    """A 64-bit difference hash: similar images get similar hashes."""
    from PIL import Image

    with Image.open(path) as img:
        small = img.convert("L").resize((size + 1, size), Image.Resampling.LANCZOS)
        px = [int(v) for v in np.asarray(small).ravel()]
    bits = 0
    for row in range(size):
        for col in range(size):
            left = px[row * (size + 1) + col]
            right = px[row * (size + 1) + col + 1]
            bits = (bits << 1) | (left > right)
    return bits


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def make_splits(
    photos: Iterable[dict],
    queries_per_place: int = 4,
    hasher: Callable[[Path], int] | None = dhash,
    root: Path = ROOT,
) -> list[Row]:
    usable = [p for p in photos if p.get("local_path") and (root / p["local_path"]).exists()]

    # Drop photos that are filed under more than one place.
    owners: dict[int, set[str]] = defaultdict(set)
    for p in usable:
        owners[p["commons_id"]].add(p["place_key"])
    ambiguous = {cid for cid, keys in owners.items() if len(keys) > 1}
    if ambiguous:
        log.info("Dropping %d photos filed under more than one place", len(ambiguous))

    by_place: dict[str, list[dict]] = defaultdict(list)
    seen: set[int] = set()
    for p in usable:
        cid = p["commons_id"]
        if cid in ambiguous or cid in seen:
            continue
        seen.add(cid)
        by_place[p["place_key"]].append(p)

    rows: list[Row] = []

    def as_rows(items: list[dict], split: str, role: str) -> list[Row]:
        return [Row(p["commons_id"], p["place_key"], split, role, p["local_path"]) for p in items]

    for place_key, items in sorted(by_place.items()):
        split = split_for_place(place_key, len(items))
        if split == "train":
            rows += as_rows(items, split, "train")
            continue
        if split == "unknown":
            rows += as_rows(items, split, "query")
            continue
        # val / test: pick queries deterministically, the rest is gallery
        ordered = sorted(items, key=lambda p: stable_fraction(str(p["commons_id"])))
        # Up to `queries_per_place` queries, but never more than half the photos,
        # so every val/test place keeps at least half its photos as references.
        n_query = max(1, min(queries_per_place, len(ordered) // 2))
        queries, gallery = ordered[:n_query], ordered[n_query:]
        if hasher is not None:
            queries, gallery = _move_near_duplicates(queries, gallery, hasher, root)
        rows += as_rows(gallery, split, "gallery") + as_rows(queries, split, "query")
    return rows


def _move_near_duplicates(queries, gallery, hasher, root):
    gallery_hashes = [hasher(root / g["local_path"]) for g in gallery]
    kept = []
    for q in queries:
        h = hasher(root / q["local_path"])
        if any(hamming(h, g) <= DHASH_NEAR_DUPLICATE_BITS for g in gallery_hashes):
            gallery.append(q)
            gallery_hashes.append(h)
        else:
            kept.append(q)
    return kept, gallery


def check_no_leakage(rows: Sequence[Row]) -> None:
    """Raise if any place appears in more than one split, or a held-out place trains."""
    splits_per_place: dict[str, set[str]] = defaultdict(set)
    for r in rows:
        splits_per_place[r.place_key].add(r.split)
        if r.split != "train" and r.role == "train":
            raise AssertionError(f"Held-out place {r.place_key} has a training photo")
        if r.split == "unknown" and r.role != "query":
            raise AssertionError(f"Unknown place {r.place_key} would be indexed")
    mixed = {k: v for k, v in splits_per_place.items() if len(v) > 1}
    if mixed:
        raise AssertionError(f"Places in more than one split: {list(mixed)[:5]}")
    ids = Counter(r.photo_id for r in rows)
    if dupes := [i for i, n in ids.items() if n > 1]:
        raise AssertionError(f"Photos used twice: {dupes[:5]}")


def write_splits(rows: Sequence[Row], path: Path = SPLITS_CSV) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(Row.__dataclass_fields__))
        writer.writeheader()
        for r in rows:
            writer.writerow(asdict(r))


def read_splits(path: Path = SPLITS_CSV) -> list[Row]:
    with path.open(newline="") as fh:
        return [
            Row(int(r["photo_id"]), r["place_key"], r["split"], r["role"], r["path"])
            for r in csv.DictReader(fh)
        ]


def summary(rows: Sequence[Row]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for split in ("train", "val", "test", "unknown"):
        part = [r for r in rows if r.split == split]
        out[split] = {
            "places": len({r.place_key for r in part}),
            "photos": len(part),
            "queries": sum(r.role == "query" for r in part),
        }
    return out


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--photos", type=Path, default=PROCESSED_DIR / "photos.jsonl")
    parser.add_argument("--queries-per-place", type=int, default=4)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    rows = make_splits(read_jsonl(args.photos), args.queries_per_place)
    check_no_leakage(rows)
    write_splits(rows)
    for split, s in summary(rows).items():
        print(
            f"{split:8s} {s['places']:4d} places  {s['photos']:5d} photos  "
            f"{s['queries']:4d} queries"
        )


if __name__ == "__main__":
    main()
