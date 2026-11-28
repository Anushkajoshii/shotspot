"""Import a Movie Scene Map CC0 download and merge it with our Wikidata places.

Movie Scene Map (moviescenemap.com) publishes its whole atlas as GeoJSON or
CSV under CC0. Download it by hand from the site into
data/raw/moviescenemap/ (any .geojson, .json or .csv file there is read).

Their data is also built from Wikidata, so most places will already be known.
We merge duplicates in two ways:
  1. Same Wikidata QID  -> same place.
  2. No QID, but a very similar name within 150 m -> same place.
Only film and TV locations are kept. Games, anime and manga use "narrative
location", which is where a story is set, not where a camera stood.

Run it:  uv run python -m data_pipeline.moviescenemap
Output:  data/processed/places_merged.jsonl
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import math
import re
import unicodedata
from collections.abc import Iterable, Iterator, Sequence
from difflib import SequenceMatcher
from pathlib import Path

from data_pipeline.config import CITIES, PROCESSED_DIR, RAW_DIR, City
from data_pipeline.io import read_jsonl, write_jsonl
from data_pipeline.models import Place

log = logging.getLogger(__name__)

SOURCE = "moviescenemap"
SOURCE_URL = "https://moviescenemap.com"
MERGE_RADIUS_M = 150
NAME_SIMILARITY = 0.85

# Column names vary between exports, so we accept a few spellings of each.
FIELD_ALIASES = {
    "name": ["name", "title", "label", "place", "location", "place_name"],
    "qid": ["wikidata", "wikidata_id", "qid", "id", "wikidata_qid", "item"],
    "lat": ["lat", "latitude", "y"],
    "lon": ["lon", "lng", "long", "longitude", "x"],
    "kind": ["kind", "type", "category", "media_type"],
    "rank": ["fame_rank", "rank", "fame", "popularity"],
    "count": ["production_count", "productions", "count", "n_productions"],
}
SKIP_KINDS = {"game", "games", "video game", "anime", "manga", "book", "novel"}
QID_RE = re.compile(r"Q\d+")


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def normalise_name(name: str) -> str:
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-z0-9 ]", " ", text.lower())
    text = re.sub(r"\b(the|of|and)\b", " ", text)
    return " ".join(text.split())


def same_name(a: str, b: str) -> bool:
    na, nb = normalise_name(a), normalise_name(b)
    if not na or not nb:
        return False
    return na == nb or SequenceMatcher(None, na, nb).ratio() >= NAME_SIMILARITY


def _pick(row: dict, field: str):
    lowered = {k.lower(): v for k, v in row.items()}
    for alias in FIELD_ALIASES[field]:
        if alias in lowered and lowered[alias] not in (None, ""):
            return lowered[alias]
    return None


def _to_float(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def city_for(lat: float, lon: float, cities: Sequence[City] = CITIES) -> City | None:
    for city in cities:
        if haversine_m(lat, lon, city.lat, city.lon) <= city.radius_km * 1000:
            return city
    return None


def iter_raw_rows(path: Path) -> Iterator[dict]:
    """Yield flat dicts from a GeoJSON or CSV file."""
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as fh:
            yield from csv.DictReader(fh)
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    features = data.get("features", data) if isinstance(data, dict) else data
    for feat in features:
        props = dict(feat.get("properties") or {})
        geom = feat.get("geometry") or {}
        if geom.get("type") == "Point" and len(geom.get("coordinates", [])) >= 2:
            props.setdefault("lon", geom["coordinates"][0])
            props.setdefault("lat", geom["coordinates"][1])
        yield props


def rows_to_places(rows: Iterable[dict], cities: Sequence[City] = CITIES) -> list[Place]:
    places = []
    for row in rows:
        kind = str(_pick(row, "kind") or "").strip().lower()
        if kind in SKIP_KINDS:
            continue
        name = _pick(row, "name")
        lat, lon = _to_float(_pick(row, "lat")), _to_float(_pick(row, "lon"))
        if not name or lat is None or lon is None:
            continue
        city = city_for(lat, lon, cities)
        if city is None:
            continue
        qid_match = QID_RE.search(str(_pick(row, "qid") or ""))
        count = _to_float(_pick(row, "count")) or 0
        places.append(
            Place(
                name=str(name).strip(),
                wikidata_qid=qid_match.group(0) if qid_match else None,
                city=city.name,
                country=city.country,
                lat=lat,
                lon=lon,
                precision="spot",
                popularity=int(count) * 10,
                source=SOURCE,
                source_url=SOURCE_URL,
            )
        )
    return places


def merge_places(base: Iterable[Place], extra: Iterable[Place]) -> tuple[list[Place], int]:
    """Add `extra` places to `base`, merging duplicates. Returns (places, merged_count)."""
    merged: list[Place] = list(base)
    by_qid = {p.wikidata_qid: i for i, p in enumerate(merged) if p.wikidata_qid}
    dupes = 0
    for place in extra:
        idx = by_qid.get(place.wikidata_qid) if place.wikidata_qid else None
        if idx is None:
            idx = next(
                (
                    i
                    for i, p in enumerate(merged)
                    if haversine_m(p.lat, p.lon, place.lat, place.lon) <= MERGE_RADIUS_M
                    and same_name(p.name, place.name)
                ),
                None,
            )
        if idx is None:
            merged.append(place)
            if place.wikidata_qid:
                by_qid[place.wikidata_qid] = len(merged) - 1
            continue
        dupes += 1
        known = merged[idx]
        merged[idx] = known.model_copy(
            update={
                "popularity": max(known.popularity, place.popularity),
                "wikidata_qid": known.wikidata_qid or place.wikidata_qid,
            }
        )
    return merged, dupes


def run(raw_dir: Path = RAW_DIR / "moviescenemap") -> dict[str, int]:
    files = sorted(
        p for p in raw_dir.glob("*") if p.suffix.lower() in {".geojson", ".json", ".csv"}
    )
    if not files:
        raise SystemExit(
            f"No Movie Scene Map file found in {raw_dir}.\n"
            "Download the GeoJSON or CSV from https://moviescenemap.com and put it there."
        )
    extra: list[Place] = []
    for f in files:
        extra.extend(rows_to_places(iter_raw_rows(f)))

    wikidata_places = PROCESSED_DIR / "wikidata" / "places.jsonl"
    base = [Place(**r) for r in read_jsonl(wikidata_places)] if wikidata_places.exists() else []
    merged, dupes = merge_places(base, extra)
    written = write_jsonl(PROCESSED_DIR / "places_merged.jsonl", merged)
    return {"read": len(extra), "duplicates_merged": dupes, "places_total": written}


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR / "moviescenemap")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    counts = run(args.raw_dir)
    print("Done:", ", ".join(f"{k}={v}" for k, v in counts.items()))


if __name__ == "__main__":
    main()
