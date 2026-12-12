"""Well-known public landmarks that ShotSpot can recognise before any film is linked.

Wikidata records very few filming locations in India (only a handful of
spots in Mumbai, Jaipur and Goa). But films are shot at the same famous
places again and again: forts, palaces, beaches, stations, temples, markets.
So we also collect notable public landmarks in each city. Productions get
attached to them later, from Movie Scene Map, news articles and users.

Only public places are included: the type list below has no homes, hotels,
offices or other private buildings (see ADR-004). "Notable" means the place
has Wikipedia articles in several languages and a Commons photo category.

Run it:  uv run python -m data_pipeline.landmarks
Output:  data/processed/landmarks/places.jsonl
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Iterable, Sequence
from pathlib import Path
from urllib.parse import unquote

from data_pipeline.config import CITIES, PROCESSED_DIR, City, city_by_slug
from data_pipeline.http import PoliteClient
from data_pipeline.io import write_jsonl
from data_pipeline.models import Place
from data_pipeline.wikidata import _label, _val, parse_point, qid, sparql

log = logging.getLogger(__name__)

SOURCE = "wikidata-landmark"
MIN_SITELINKS = 5

# Public place types (Wikidata P31). Deliberately no hotels, houses or offices.
PUBLIC_PLACE_TYPES: dict[str, str] = {
    "Q570116": "tourist attraction",
    "Q4989906": "monument",
    "Q57821": "fortification",
    "Q1785071": "fort",
    "Q16560": "palace",
    "Q40080": "beach",
    "Q44539": "temple",
    "Q842402": "Hindu temple",
    "Q32815": "mosque",
    "Q16970": "church building",
    "Q2977": "cathedral",
    "Q55488": "railway station",
    "Q12280": "bridge",
    "Q22698": "park",
    "Q33506": "museum",
    "Q174782": "town square",
    "Q79007": "street",
    "Q34442": "road",
    "Q1229765": "promenade",
    "Q23397": "lake",
    "Q54050": "hill",
    "Q483110": "stadium",
    "Q330284": "marketplace",
    "Q132510": "market",
    "Q24354": "theatre building",
    "Q41253": "movie theater",
    "Q39614": "cemetery",
    "Q12518": "tower",
    "Q2319498": "landmark",
    "Q811979": "architectural structure",
    "Q839954": "archaeological site",
    "Q9259": "World Heritage Site",
    "Q1107656": "garden",
    "Q194195": "amusement park",
    "Q43501": "zoo",
    "Q1497364": "building complex",
    "Q3914": "school",  # campuses are often filmed and are public institutions
    "Q3918": "university",
    "Q11303": "skyscraper",
    "Q1248784": "airport",
    "Q12323": "dam",
    "Q35509": "cave",
    "Q34038": "waterfall",
    "Q46169": "national park",
    "Q15324": "body of water",
    "Q12277": "arch",
    "Q143912": "triumphal arch",
    "Q483453": "fountain",
    "Q39715": "lighthouse",
    "Q1068842": "clock tower",
    "Q179700": "statue",
    "Q1191981": "stepwell",
    "Q1144651": "gurdwara",
    "Q163687": "basilica",
    "Q5393308": "Buddhist temple",
    "Q2078324": "Jain temple",
    "Q1244442": "school building",
    "Q2087181": "historic house museum",
    "Q53060": "gate",
    "Q82117": "city gate",
    "Q5003624": "memorial",
    "Q1081138": "historic site",
    "Q2065736": "cultural property",
    "Q860861": "sculpture",
    "Q12570": "suspension bridge",
    "Q1440300": "observation tower",
    # Added after testers found Marine Drive, Mumbai missing (it's a
    # "thoroughfare" and a "promenade" with a different ID) and no film studio.
    "Q83620": "thoroughfare",
    "Q787113": "promenade",
    "Q54114": "boulevard",
    "Q1359152": "sea wall",
    "Q1851368": "waterfront",
    "Q3543043": "quay",
    "Q1010155": "ghat",
    "Q381885": "tomb",
    "Q162875": "mausoleum",
    "Q15243209": "historic district",
    "Q1497375": "architectural ensemble",
    "Q375336": "film studio",
    "Q21550789": "motion picture studio",
    "Q2416723": "theme park",
    "Q48356": "minaret",
    "Q131681": "reservoir",
    "Q55485": "terminal station",
    "Q2639699": "dargah",
    "Q537127": "road bridge",
    "Q158555": "cable-stayed bridge",
}

LANDMARKS_QUERY = """
SELECT ?loc ?locLabel ?coord ?commonscat ?image ?sitelinks WHERE {{
  SERVICE wikibase:around {{
    ?loc wdt:P625 ?coord .
    bd:serviceParam wikibase:center "Point({lon} {lat})"^^geo:wktLiteral .
    bd:serviceParam wikibase:radius "{radius_km}" .
  }}
  ?loc wdt:P31 ?type ;
       wdt:P373 ?commonscat ;
       wikibase:sitelinks ?sitelinks .
  VALUES ?type {{ {types} }}
  FILTER(?sitelinks >= {min_sitelinks})
  OPTIONAL {{ ?loc wdt:P18 ?image }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,mul,hi,ko". }}
}}
"""


def parse_landmark_rows(bindings: Iterable[dict], city: City) -> list[Place]:
    places: dict[str, Place] = {}
    for row in bindings:
        loc = qid(row["loc"]["value"])
        name = _label(row, "locLabel")
        if not name or loc in places or loc == city.wikidata_qid:
            continue
        lat, lon = parse_point(row["coord"]["value"])
        image = _val(row, "image")
        places[loc] = Place(
            name=name,
            wikidata_qid=loc,
            city=city.name,
            country=city.country,
            lat=lat,
            lon=lon,
            precision="spot",
            commons_category=_val(row, "commonscat"),
            image=unquote(image.rsplit("/", 1)[-1]) if image else None,
            popularity=int(_val(row, "sitelinks") or 0),
            source=SOURCE,
            source_url=f"https://www.wikidata.org/wiki/{loc}",
        )
    return list(places.values())


def fetch_city(client: PoliteClient, city: City, min_sitelinks: int) -> list[Place]:
    query = LANDMARKS_QUERY.format(
        lat=city.lat,
        lon=city.lon,
        radius_km=city.radius_km,
        types=" ".join(f"wd:{q}" for q in PUBLIC_PLACE_TYPES),
        min_sitelinks=min(min_sitelinks, city.min_sitelinks),
    )
    log.info("Asking Wikidata for landmarks in %s", city.name)
    return parse_landmark_rows(sparql(client, query), city)


def run(
    cities: Sequence[City], min_sitelinks: int = MIN_SITELINKS, out: Path | None = None
) -> dict[str, int]:
    places: dict[str, Place] = {}
    with PoliteClient(min_interval_s=2.0) as client:
        for city in cities:
            found = fetch_city(client, city, min_sitelinks)
            for p in found:
                places.setdefault(p.key, p)
            log.info("%s: %d landmarks", city.name, len(found))
    out = out or PROCESSED_DIR / "landmarks" / "places.jsonl"
    written = write_jsonl(out, places.values())
    return {"landmarks": written}


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--city", action="append", help="City slug; repeat for more.")
    parser.add_argument("--min-sitelinks", type=int, default=MIN_SITELINKS)
    parser.add_argument("--out", type=Path, help="write here (a wave-2 city's own folder)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    cities = [city_by_slug(s) for s in args.city] if args.city else CITIES
    counts = run(cities, args.min_sitelinks, args.out)
    print("Saved:", ", ".join(f"{v} {k}" for k, v in counts.items()))


if __name__ == "__main__":
    main()
