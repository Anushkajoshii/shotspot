"""Street-level photos of each Mumbai spot from Mapillary, facing the spot.

Commons photos are tidy, well-framed shots. What people upload looks more
like street-level phone photos, which Mapillary has (CC BY-SA). For each spot
we ask for photos taken 15 to 150 m away whose camera faced the spot (compass
heading within 35 degrees of the bearing to it), so they show the place and
not the road behind the photographer. At most a few per photo sequence, so one
drive past doesn't fill the list.

Run it:  uv run python -m data_pipeline.mapillary --max-per-place 60 [--city hyderabad]
Output:  data/raw/mapillary/<place>/<id>.jpg and data/processed/<city>/mapillary.jsonl
"""

from __future__ import annotations

import argparse
import logging
import math
from collections import defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path

from pydantic import BaseModel

from data_pipeline.config import PROCESSED_DIR, RAW_DIR, ROOT, city_dir, get_settings
from data_pipeline.http import PoliteClient
from data_pipeline.io import read_jsonl, write_jsonl
from data_pipeline.models import Place

log = logging.getLogger(__name__)

API = "https://graph.mapillary.com/images"
PLACES = PROCESSED_DIR / "mumbai" / "places.jsonl"
OUT = PROCESSED_DIR / "mumbai" / "mapillary.jsonl"
PHOTO_DIR = RAW_DIR / "mapillary"
MIN_M, MAX_M = 15.0, 150.0
MAX_TURN_DEG = 35.0
MAX_PER_SEQUENCE = 3
FIELDS = (
    "id,thumb_1024_url,captured_at,compass_angle,computed_compass_angle,geometry,sequence,creator"
)


class StreetPhoto(BaseModel):
    photo_id: str
    place_key: str
    path: str
    lat: float
    lon: float
    heading: float
    distance_m: float
    captured_at: int | None = None
    sequence: str | None = None
    author: str | None = None
    licence: str = "CC BY-SA 4.0"
    source_url: str


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compass bearing from point 1 to point 2, 0 = north, clockwise."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def turn_deg(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


def bbox_around(lat: float, lon: float, metres: float) -> str:
    dlat = metres / 111_320
    dlon = metres / (111_320 * math.cos(math.radians(lat)))
    return f"{lon - dlon},{lat - dlat},{lon + dlon},{lat + dlat}"


def facing(place: Place, items: Iterable[dict], limit: int) -> list[StreetPhoto]:
    """Photos 15-150 m from the place whose camera faced it, closest first."""
    picked: list[StreetPhoto] = []
    for it in items:
        coords = (it.get("geometry") or {}).get("coordinates") or []
        heading = it.get("computed_compass_angle", it.get("compass_angle"))
        if len(coords) != 2 or heading is None or not it.get("thumb_1024_url"):
            continue
        lon, lat = float(coords[0]), float(coords[1])
        d = distance_m(lat, lon, place.lat, place.lon)
        if not MIN_M <= d <= MAX_M:
            continue
        if turn_deg(float(heading), bearing_deg(lat, lon, place.lat, place.lon)) > MAX_TURN_DEG:
            continue
        creator = it.get("creator") or {}
        picked.append(
            StreetPhoto(
                photo_id=str(it["id"]),
                place_key=place.key,
                path="",
                lat=lat,
                lon=lon,
                heading=float(heading),
                distance_m=round(d, 1),
                captured_at=it.get("captured_at"),
                sequence=it.get("sequence"),
                author=creator.get("username"),
                source_url=f"https://www.mapillary.com/app/?pKey={it['id']}",
            )
        )
    picked.sort(key=lambda p: (p.distance_m, p.photo_id))
    per_seq: dict[str | None, int] = defaultdict(int)
    out = []
    for p in picked:
        if p.sequence and per_seq[p.sequence] >= MAX_PER_SEQUENCE:
            continue
        per_seq[p.sequence] += 1
        out.append(p)
    return out[:limit]


def run(places: Sequence[Place], limit: int, download: bool = True, out: Path = OUT) -> int:
    token = get_settings().mapillary_token
    if not token.startswith("MLY|"):
        raise SystemExit("Set MAPILLARY_TOKEN in .env (it starts with MLY|).")
    rows: list[StreetPhoto] = []
    with (
        PoliteClient(
            min_interval_s=0.2, headers={"Authorization": f"OAuth {token}"},
            auth_host="graph.mapillary.com",
        ) as api,
        PoliteClient(min_interval_s=0.05) as cdn,
    ):  # fmt: skip
        for i, place in enumerate(places, 1):
            try:
                data = api.get_json(
                    API,
                    {"fields": FIELDS, "bbox": bbox_around(place.lat, place.lon, MAX_M),
                     "limit": "2000"},
                    use_cache=False,
                )  # fmt: skip
                items = data.get("data", [])
                urls = {str(it["id"]): it["thumb_1024_url"] for it in items if it.get("id")}
                for p in facing(place, items, limit):
                    dest = PHOTO_DIR / place.key / f"{p.photo_id}.jpg"
                    if download:
                        cdn.download(urls[p.photo_id], dest)
                    rows.append(p.model_copy(update={"path": str(dest.relative_to(ROOT))}))
            except Exception as e:  # one spot shouldn't stop the run
                log.warning("Skipped %s: %s", place.name, type(e).__name__)
            if i % 20 == 0:
                log.info("%d/%d spots, %d photos", i, len(places), len(rows))
    return write_jsonl(out, rows)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--max-per-place", type=int, default=60)
    parser.add_argument("--no-download", action="store_true")
    parser.add_argument("--city", default="mumbai", help="a wave-2 city slug (ADR-035)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    base = city_dir(args.city)
    places = [Place.model_validate(r) for r in read_jsonl(base / "places.jsonl")]
    out = base / "mapillary.jsonl"
    print(f"Wrote {run(places, args.max_per_place, not args.no_download, out)} photos to {out}")


if __name__ == "__main__":
    main()
