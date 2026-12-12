"""Filming locations, productions and cast from Wikidata.

For each city we ask Wikidata: "which films, series and music videos list a
filming location (P915) whose coordinates (P625) fall within this radius?"
Then we fetch the cast (P161), singers (P175) and directors (P57) of those
productions.

Run it:  uv run python -m data_pipeline.wikidata --city mumbai
Output:  data/processed/wikidata/{places,productions,people,shots,credits}.jsonl
"""

from __future__ import annotations

import argparse
import logging
from collections import defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path
from urllib.parse import unquote

from data_pipeline.config import CACHE_DIR, CITIES, PROCESSED_DIR, City, city_by_slug
from data_pipeline.http import PoliteClient
from data_pipeline.io import write_jsonl
from data_pipeline.models import Credit, Person, Place, Precision, Production, Shot

log = logging.getLogger(__name__)

SPARQL_URL = "https://query.wikidata.org/sparql"
SOURCE = "wikidata"

# Wikidata "instance of" (P31) values we care about, mapped to our types.
PRODUCTION_TYPES: dict[str, str] = {
    "Q11424": "film",  # film
    "Q24862": "film",  # short film
    "Q506240": "film",  # television film
    "Q93204": "film",  # documentary film
    "Q20650540": "film",  # anthology film
    "Q5398426": "series",  # television series
    "Q526877": "series",  # web series
    "Q1259759": "series",  # miniseries
    "Q21191270": "series",  # television series episode
    "Q3464665": "series",  # television series season
    "Q193977": "music_video",  # music video
}
# When an item has several types, the most specific one wins.
TYPE_PRIORITY = ["music_video", "series", "film"]

CITY_TYPES = {
    "Q515",
    "Q1637706",
    "Q200250",
    "Q486972",
    "Q15284",
    "Q1549591",
    "Q1093829",
    "Q5119",
    "Q35657",
    "Q10864048",
    "Q1352230",
    "Q13218690",
    "Q174844",
}
AREA_TYPES = {
    "Q123705",
    "Q149621",
    "Q2983893",
    "Q1394476",
    "Q188509",
    "Q3957",
    "Q532",
    "Q5084",
    "Q12813115",
    "Q1907114",
    "Q17468533",
    "Q22698",
    "Q46831",
}

LOCATIONS_QUERY = """
SELECT ?prod ?prodLabel ?ptype ?pubdate ?imdb ?yt
       ?loc ?locLabel ?ltype ?coord ?commonscat ?image ?sitelinks
WHERE {{
  SERVICE wikibase:around {{
    ?loc wdt:P625 ?coord .
    bd:serviceParam wikibase:center "Point({lon} {lat})"^^geo:wktLiteral .
    bd:serviceParam wikibase:radius "{radius_km}" .
  }}
  ?prod wdt:P915 ?loc ;
        wdt:P31 ?ptype .
  VALUES ?ptype {{ {ptypes} }}
  OPTIONAL {{ ?loc wdt:P31 ?ltype }}
  OPTIONAL {{ ?prod wdt:P577 ?pubdate }}
  OPTIONAL {{ ?prod wdt:P345 ?imdb }}
  OPTIONAL {{ ?prod wdt:P1651 ?yt }}
  OPTIONAL {{ ?loc wdt:P373 ?commonscat }}
  OPTIONAL {{ ?loc wdt:P18 ?image }}
  OPTIONAL {{ ?loc wikibase:sitelinks ?sitelinks }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,mul,hi,ko". }}
}}
"""

CREDITS_QUERY = """
SELECT ?prod ?person ?personLabel ?prop WHERE {{
  VALUES ?prod {{ {prods} }}
  VALUES ?prop {{ wdt:P161 wdt:P175 wdt:P57 }}
  ?prod ?prop ?person .
  ?person wdt:P31 wd:Q5 .
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,mul,hi,ko". }}
}}
"""

ROLE_BY_PROP = {"P161": "actor", "P175": "singer", "P57": "director"}


def qid(uri: str) -> str:
    """'http://www.wikidata.org/entity/Q42' -> 'Q42'."""
    return uri.rsplit("/", 1)[-1]


def parse_point(wkt: str) -> tuple[float, float]:
    """'Point(72.83 18.92)' -> (lat, lon). Note WKT puts longitude first."""
    inner = wkt[wkt.index("(") + 1 : wkt.index(")")]
    lon_s, lat_s = inner.split()
    return float(lat_s), float(lon_s)


def precision_for(location_qid: str, types: set[str], city: City) -> Precision:
    if location_qid == city.wikidata_qid or types & CITY_TYPES:
        return "city"
    if types & AREA_TYPES:
        return "area"
    return "spot"


def _val(row: dict, key: str) -> str | None:
    cell = row.get(key)
    return cell["value"] if cell else None


def _label(row: dict, key: str) -> str | None:
    """Wikidata falls back to the QID when no label exists; treat that as missing."""
    value = _val(row, key)
    if value is None or (value.startswith("Q") and value[1:].isdigit()):
        return None
    return value


def parse_location_rows(bindings: Iterable[dict], city: City) -> dict[str, list]:
    """Turn raw SPARQL rows into clean, de-duplicated records."""
    prod_types: dict[str, set[str]] = defaultdict(set)
    prod_years: dict[str, set[int]] = defaultdict(set)
    prod_info: dict[str, dict] = {}
    loc_types: dict[str, set[str]] = defaultdict(set)
    loc_info: dict[str, dict] = {}
    pairs: set[tuple[str, str]] = set()

    for row in bindings:
        p = qid(row["prod"]["value"])
        loc = qid(row["loc"]["value"])
        title = _label(row, "prodLabel")
        loc_name = _label(row, "locLabel")
        if not title or not loc_name:
            continue
        ptype = PRODUCTION_TYPES.get(qid(row["ptype"]["value"]))
        if ptype:
            prod_types[p].add(ptype)
        if (pub := _val(row, "pubdate")) and pub[:4].lstrip("-").isdigit():
            prod_years[p].add(int(pub[:4]))
        info = prod_info.setdefault(p, {"title": title})
        info.setdefault("imdb", _val(row, "imdb"))
        info.setdefault("yt", _val(row, "yt"))

        if lt := _val(row, "ltype"):
            loc_types[loc].add(qid(lt))
        lat, lon = parse_point(row["coord"]["value"])
        linfo = loc_info.setdefault(loc, {"name": loc_name, "lat": lat, "lon": lon})
        if (cat := _val(row, "commonscat")) and "commonscat" not in linfo:
            linfo["commonscat"] = cat
        if (img := _val(row, "image")) and "image" not in linfo:
            linfo["image"] = unquote(img.rsplit("/", 1)[-1])
        if sl := _val(row, "sitelinks"):
            linfo["sitelinks"] = max(linfo.get("sitelinks", 0), int(sl))
        pairs.add((p, loc))

    productions = []
    for p, info in prod_info.items():
        types = prod_types.get(p)
        if not types:
            continue
        ptype = next(t for t in TYPE_PRIORITY if t in types)
        productions.append(
            Production(
                title=info["title"],
                type=ptype,
                year=min(prod_years[p]) if prod_years.get(p) else None,
                wikidata_qid=p,
                imdb_id=info.get("imdb"),
                source=SOURCE,
                source_url=f"https://www.wikidata.org/wiki/{p}",
            )
        )
    kept = {pr.wikidata_qid for pr in productions}

    shot_count: dict[str, int] = defaultdict(int)
    for p, loc in pairs:
        if p in kept:
            shot_count[loc] += 1

    places = [
        Place(
            name=info["name"],
            wikidata_qid=loc,
            city=city.name,
            country=city.country,
            lat=info["lat"],
            lon=info["lon"],
            precision=precision_for(loc, loc_types.get(loc, set()), city),
            commons_category=info.get("commonscat"),
            image=info.get("image"),
            popularity=shot_count[loc] * 10 + info.get("sitelinks", 0),
            source=SOURCE,
            source_url=f"https://www.wikidata.org/wiki/{loc}",
        )
        for loc, info in loc_info.items()
        if shot_count[loc] > 0
    ]
    shots = [
        Shot(
            production_qid=p,
            place_key=loc,
            source=SOURCE,
            source_url=f"https://www.wikidata.org/wiki/{p}#P915",
        )
        for p, loc in sorted(pairs)
        if p in kept
    ]
    return {"places": places, "productions": productions, "shots": shots}


def parse_credit_rows(bindings: Iterable[dict]) -> tuple[list[Person], list[Credit]]:
    people: dict[str, Person] = {}
    credits: set[tuple[str, str, str]] = set()
    for row in bindings:
        name = _label(row, "personLabel")
        if not name:
            continue
        person = qid(row["person"]["value"])
        role = ROLE_BY_PROP.get(qid(row["prop"]["value"]))
        if role is None:
            continue
        people.setdefault(person, Person(name=name, wikidata_qid=person, source=SOURCE))
        credits.add((qid(row["prod"]["value"]), person, role))
    return list(people.values()), [
        Credit(production_qid=p, person_qid=q, role=r) for p, q, r in sorted(credits)
    ]


def sparql(client: PoliteClient, query: str) -> list[dict]:
    payload = client.get_json(SPARQL_URL, method="POST", data={"query": query, "format": "json"})
    return payload["results"]["bindings"]


def fetch_city(client: PoliteClient, city: City) -> dict[str, list]:
    query = LOCATIONS_QUERY.format(
        lat=city.lat,
        lon=city.lon,
        radius_km=city.radius_km,
        ptypes=" ".join(f"wd:{q}" for q in PRODUCTION_TYPES),
    )
    log.info("Asking Wikidata about %s", city.name)
    return parse_location_rows(sparql(client, query), city)


def fetch_credits(
    client: PoliteClient, production_qids: Sequence[str], batch: int = 150
) -> tuple[list[Person], list[Credit]]:
    people: dict[str, Person] = {}
    credits: list[Credit] = []
    for i in range(0, len(production_qids), batch):
        chunk = production_qids[i : i + batch]
        query = CREDITS_QUERY.format(prods=" ".join(f"wd:{q}" for q in chunk))
        ps, cs = parse_credit_rows(sparql(client, query))
        for p in ps:
            people.setdefault(p.wikidata_qid or p.name, p)
        credits.extend(cs)
    return list(people.values()), credits


def run(
    cities: Sequence[City], with_credits: bool = True, fresh: bool = False, out: Path | None = None
) -> dict[str, int]:
    places: dict[str, Place] = {}
    productions: dict[str, Production] = {}
    shots: dict[tuple[str, str], Shot] = {}
    # fresh=True asks Wikidata again instead of reusing saved answers (weekly runs).
    with PoliteClient(
        min_interval_s=1.0, cache_dir=None if fresh else CACHE_DIR / "http"
    ) as client:
        for city in cities:
            result = fetch_city(client, city)
            for pl in result["places"]:
                places.setdefault(pl.key, pl)
            for pr in result["productions"]:
                productions.setdefault(pr.wikidata_qid or pr.title, pr)
            for sh in result["shots"]:
                shots.setdefault((sh.production_qid, sh.place_key), sh)
            log.info(
                "%s: %d places, %d productions",
                city.name,
                len(result["places"]),
                len(result["productions"]),
            )
        people, credits = ([], [])
        if with_credits and productions:
            people, credits = fetch_credits(client, sorted(productions))

    out = out or PROCESSED_DIR / "wikidata"
    return {
        "places": write_jsonl(out / "places.jsonl", places.values()),
        "productions": write_jsonl(out / "productions.jsonl", productions.values()),
        "shots": write_jsonl(out / "shots.jsonl", shots.values()),
        "people": write_jsonl(out / "people.jsonl", people),
        "credits": write_jsonl(out / "credits.jsonl", credits),
    }


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--city", action="append", help="City slug; repeat for more. Default: all cities."
    )
    parser.add_argument("--no-credits", action="store_true", help="Skip cast and crew.")
    parser.add_argument(
        "--fresh", action="store_true", help="Ask Wikidata again; ignore saved answers."
    )
    parser.add_argument("--out", type=Path, help="write here (a wave-2 city's own folder)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    cities = [city_by_slug(s) for s in args.city] if args.city else CITIES
    counts = run(cities, with_credits=not args.no_credits, fresh=args.fresh, out=args.out)
    print("Saved:", ", ".join(f"{v} {k}" for k, v in counts.items()))


if __name__ == "__main__":
    main()
