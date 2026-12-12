"""The Mumbai spot list: the public places ShotSpot covers in depth (ADR-022).

Starts from every spot-level Mumbai place we already know (Wikidata landmarks
and filming locations, data/processed/places_merged.jsonl) and keeps the ones
a visitor can actually go to and stand in. Studios and sets (Film City,
Mehboob, Filmistan...) are out: the point is real places people visit.
Homes, residential towers and hotels are out too (ADR-004).

Wikidata's landmark query (landmarks.py) misses many places films use again
and again, such as Dhobi Ghat, Banganga Tank or Carter Road, because they have
few Wikipedia articles or an unusual type. EXTRA_SPOTS lists them by Wikidata
id; each is kept only if its coordinates are inside Mumbai.

Wave-2 cities (ADR-035) use the same rules: `--city hyderabad` reads the
landmarks and filming places that `make city` saved in data/processed/<city>/
and keeps the public spots inside the city's box. Only Mumbai has a
hand-checked EXTRA_SPOTS list.

Run it:  uv run python -m data_pipeline.mumbai [--city SLUG]
Output:  data/processed/<city>/places.jsonl (Place rows, most-known first)
"""

from __future__ import annotations

import argparse
import logging
import re
from collections.abc import Iterable, Sequence

from data_pipeline.config import PROCESSED_DIR, City, city_by_slug, city_dir
from data_pipeline.http import PoliteClient
from data_pipeline.io import read_jsonl, write_jsonl
from data_pipeline.models import Place

log = logging.getLogger(__name__)

CITY = "Mumbai"
OUT = PROCESSED_DIR / "mumbai" / "places.jsonl"
SOURCE = "wikidata-mumbai"
WIKIDATA_API = "https://www.wikidata.org/w/api.php"
# Greater Mumbai, Thane and Navi Mumbai (south, west, north, east).
BBOX = (18.85, 72.75, 19.35, 73.15)

# Public places often seen in films that the landmark query doesn't return,
# by Wikidata id (checked by hand: the right place, in Mumbai). A few have no
# coordinates on Wikidata, so they carry their own (from OpenStreetMap).
EXTRA_SPOTS: dict[str, tuple[str, tuple[float, float] | None]] = {
    "Q5269642": ("Dhobi Ghat", None),
    "Q5455373": ("Mahalaxmi Racecourse", None),
    "Q5047210": ("Carter Road Promenade", None),
    "Q6349947": ("Kala Ghoda", None),
    "Q5647995": ("Hanging Gardens of Mumbai", None),
    "Q3632268": ("Nariman Point", None),
    "Q4596883": ("Chor Bazaar, Mumbai", None),
    "Q20824351": ("Mohammad Ali Road", None),
    "Q4855094": ("Banganga Tank", None),
    "Q7425788": ("Sassoon Docks", None),
    "Q5904402": ("Horniman Circle Gardens", None),
    "Q7285587": ("Rajabai Clock Tower", None),
    "Q695852": ("Bombay High Court", None),
    "Q3351467": ("Cuffe Parade", None),
    "Q649632": ("Dharavi", None),
    "Q125764090": ("Versova Beach", None),
    "Q87086043": ("Gorai Beach", None),
    "Q7113212": ("Oval Maidan", None),
    "Q177067": ("Wankhede Stadium", None),
    "Q4786546": ("Brabourne Stadium", None),
    "Q4854694": ("Bandra Kurla Complex", None),
    "Q54859383": ("Juhu Beach", (19.0988, 72.8265)),
    "Q7499285": ("Shivaji Park", None),
    "Q4832044": ("Azad Maidan", None),
    "Q7307906": ("Regal Cinema", None),
    "Q5395341": ("Eros Cinema", None),
    "Q6355601": ("Kamala Nehru Park", None),
    "Q3633207": ("Mahim Fort", None),
    "Q7458299": ("Sewri Fort", None),
    "Q1333283": ("Elphinstone College", None),
    "Q4120540": ("David Sassoon Library", None),
    "Q5049681": ("Castella de Aguada", None),
    "Q7591927": ("St. Thomas Cathedral, Mumbai", None),
    "Q97185795": ("Wellington Fountain", None),
    "Q638398": ("Bombay Stock Exchange", (18.9298, 72.8337)),
    "Q65954401": ("Reserve Bank of India Mumbai", None),
    "Q5155302": ("Marine Lines", None),
    "Q4851507": ("Ballard Estate", None),
    "Q4661699": ("Aarey Milk Colony", None),
    "Q5382857": ("Vihar Lake", None),
    "Q8519695": ("Gilbert Hill", None),
    "Q5977875": ("Madh Island", None),
}

# Film and TV studios, sets and backlots: not places a visitor stands in.
STUDIO = re.compile(
    r"\b(studios?|film ?city|filmistan|filmalaya|kamalistan|mehboob|ramoji|backlot|sound ?stage)\b",
    re.IGNORECASE,
)
# Private homes and residential or office towers (ADR-004), by name.
PRIVATE = re.compile(
    r"\b(residence|bungalow|apartments?|lodha|avighna|minerva|three sixty|india tower|"
    r"world one|antilia|mannat|jalsa|hotel|taj mahal palace|oberoi|trident)\b",
    re.IGNORECASE,
)


def keep(place: Place, city: str = CITY) -> bool:
    return (
        place.city == city
        and place.precision == "spot"
        and not STUDIO.search(place.name)
        and not PRIVATE.search(place.name)
    )


def in_box(lat: float, lon: float, box: tuple[float, float, float, float] = BBOX) -> bool:
    south, west, north, east = box
    return south <= lat <= north and west <= lon <= east


def in_mumbai(lat: float, lon: float) -> bool:
    return in_box(lat, lon, BBOX)


def entity_to_place(entity: dict, fallback: tuple[float, float] | None = None) -> Place | None:
    """A Wikidata entity as a Mumbai spot, or None (no coordinates, or outside Mumbai)."""
    claims = entity.get("claims", {})

    def first(prop: str) -> object:
        for c in claims.get(prop, []):
            value = c.get("mainsnak", {}).get("datavalue", {}).get("value")
            if value is not None:
                return value
        return None

    coord = first("P625")
    name = entity.get("labels", {}).get("en", {}).get("value")
    if isinstance(coord, dict):
        lat, lon = float(coord["latitude"]), float(coord["longitude"])
    elif fallback:
        lat, lon = fallback
    else:
        return None
    if not name:
        return None
    if not in_mumbai(lat, lon):
        return None
    image, category = first("P18"), first("P373")
    return Place(
        name=name,
        wikidata_qid=entity["id"],
        city=CITY,
        country="India",
        lat=lat,
        lon=lon,
        precision="spot",
        commons_category=category if isinstance(category, str) else None,
        image=image if isinstance(image, str) else None,
        popularity=len(entity.get("sitelinks", {})),
        source=SOURCE,
        source_url=f"https://www.wikidata.org/wiki/{entity['id']}",
    )


def fetch_extra(client: PoliteClient) -> list[Place]:
    """EXTRA_SPOTS as places, 50 Wikidata ids per request."""
    ids = list(EXTRA_SPOTS)
    out: list[Place] = []
    for i in range(0, len(ids), 50):
        data = client.get_json(
            WIKIDATA_API,
            params={"action": "wbgetentities", "ids": "|".join(ids[i : i + 50]),
                    "props": "labels|claims|sitelinks", "languages": "en", "format": "json"},
        )  # fmt: skip
        for qid_ in ids[i : i + 50]:
            name, fallback = EXTRA_SPOTS[qid_]
            place = entity_to_place(data.get("entities", {}).get(qid_, {}), fallback)
            if place is None:
                log.warning("Not usable (no coordinates or outside Mumbai): %s", name)
            else:
                out.append(place)
    return out


def spot_list(places: Iterable[Place], city: City | None = None) -> list[Place]:
    """A city's public spots (Mumbai by default), most-known first (Wikipedia
    language count). For a city with a box, a spot outside it is dropped."""
    name = city.name if city else CITY
    box = city.bbox if city else None
    kept: dict[str, Place] = {}
    for p in places:
        if keep(p, name) and (box is None or in_box(p.lat, p.lon, box)):
            kept.setdefault(p.key, p)
    return sorted(kept.values(), key=lambda p: (-(p.popularity or 0), p.name))


def run(slug: str = "mumbai") -> int:
    if slug == "mumbai":
        merged = PROCESSED_DIR / "places_merged.jsonl"
        places = [Place.model_validate(r) for r in read_jsonl(merged)]
        with PoliteClient(min_interval_s=1.0) as client:
            places += fetch_extra(client)
        spots = spot_list(places)
    else:
        city = city_by_slug(slug)
        folder = city_dir(slug)
        places = [
            Place.model_validate(r)
            for name in ("landmarks.jsonl", "wikidata/places.jsonl")
            if (folder / name).exists()
            for r in read_jsonl(folder / name)
        ]
        spots = spot_list(places, city)
    out = city_dir(slug) / "places.jsonl"
    log.info("%d public spots in %s", len(spots), slug)
    return write_jsonl(out, spots)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--city", default="mumbai", help="city slug (default mumbai)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print(f"Wrote {run(args.city)} spots to {city_dir(args.city) / 'places.jsonl'}")


if __name__ == "__main__":
    main()
