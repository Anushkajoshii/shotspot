"""Combine every place source into one de-duplicated list.

Sources, in order of trust:
  1. Wikidata filming locations (places with a known production)
  2. Wikidata landmarks (recognisable public spots, productions added later)
  3. Movie Scene Map (if a download is present)
  4. The Mumbai spot list (data_pipeline/mumbai.py), so every spot we hold
     verified photos of can be recognised

Only places in the configured cities (Mumbai, ADR-024) are written.

Duplicates are merged by Wikidata ID, or by a similar name within 150 m.

Run it:  uv run python -m data_pipeline.merge
Output:  data/processed/places_merged.jsonl
"""

from __future__ import annotations

import logging
from pathlib import Path

from data_pipeline.config import CITIES, PROCESSED_DIR, RAW_DIR
from data_pipeline.io import read_jsonl, write_jsonl
from data_pipeline.models import Place
from data_pipeline.moviescenemap import load_raw, merge_places

log = logging.getLogger(__name__)

MERGED = PROCESSED_DIR / "places_merged.jsonl"


FIELDS = set(Place.model_fields)


def _load(path: Path) -> list[Place]:
    if not path.exists():
        return []
    return [Place(**{k: v for k, v in r.items() if k in FIELDS}) for r in read_jsonl(path)]


def run() -> dict[str, int]:
    places = _load(PROCESSED_DIR / "wikidata" / "places.jsonl")
    counts = {"filming": len(places)}
    landmarks = _load(PROCESSED_DIR / "landmarks" / "places.jsonl")
    places, dupes_lm = merge_places(places, landmarks)
    counts["landmarks_new"] = len(landmarks) - dupes_lm
    msm = load_raw(RAW_DIR / "moviescenemap")
    places, dupes_msm = merge_places(places, msm)
    counts["moviescenemap_new"] = len(msm) - dupes_msm
    spots = _load(PROCESSED_DIR / "mumbai" / "places.jsonl")
    places, dupes_spots = merge_places(places, spots)
    counts["mumbai_spots_new"] = len(spots) - dupes_spots
    cities = {c.name for c in CITIES}
    counts["other_cities_dropped"] = sum(p.city not in cities for p in places)
    counts["total"] = write_jsonl(MERGED, [p for p in places if p.city in cities])
    return counts


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print("Done:", ", ".join(f"{k}={v}" for k, v in run().items()))


if __name__ == "__main__":
    main()
