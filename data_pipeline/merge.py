"""Combine every place source into one de-duplicated list.

Sources, in order of trust:
  1. Wikidata filming locations (places with a known production)
  2. Wikidata landmarks (recognisable public spots, productions added later)
  3. Movie Scene Map (if a download is present)

Duplicates are merged by Wikidata ID, or by a similar name within 150 m.

Run it:  uv run python -m data_pipeline.merge
Output:  data/processed/places_merged.jsonl
"""

from __future__ import annotations

import logging
from pathlib import Path

from data_pipeline.config import PROCESSED_DIR, RAW_DIR
from data_pipeline.io import read_jsonl, write_jsonl
from data_pipeline.models import Place
from data_pipeline.moviescenemap import load_raw, merge_places

log = logging.getLogger(__name__)

MERGED = PROCESSED_DIR / "places_merged.jsonl"


def _load(path: Path) -> list[Place]:
    return [Place(**r) for r in read_jsonl(path)] if path.exists() else []


def run() -> dict[str, int]:
    places = _load(PROCESSED_DIR / "wikidata" / "places.jsonl")
    counts = {"filming": len(places)}
    landmarks = _load(PROCESSED_DIR / "landmarks" / "places.jsonl")
    places, dupes_lm = merge_places(places, landmarks)
    counts["landmarks_new"] = len(landmarks) - dupes_lm
    msm = load_raw(RAW_DIR / "moviescenemap")
    places, dupes_msm = merge_places(places, msm)
    counts["moviescenemap_new"] = len(msm) - dupes_msm
    counts["total"] = write_jsonl(MERGED, places)
    return counts


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print("Done:", ", ".join(f"{k}={v}" for k, v in run().items()))


if __name__ == "__main__":
    main()
