"""Photos for ShotGuessr, the daily guess-the-spot game (build plan M19).

One round per catalogue spot that has a credited, freely licensed photo
(the same licence rule as everywhere: no NC, no ND). Difficulty comes from
where the model itself goes wrong: 9 of 10 of its wrong answers name a spot
within 1 km of the right one, so a spot with many close neighbours is hard,
and a famous one is easier for people.

Photos looked at by hand and left out are in guessr_skip.json: a station board
prints the answer, and a portrait or a map shows no place to guess. The list
names the photo, so a spot comes back once its catalogue photo changes.

    uv run python -m data_pipeline.guessr_rounds [--bundle VERSION]
Output: web/src/lib/guessr.json (public: names, coordinates, photo credits)
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from api.recognise import with_covers
from data_pipeline.commons import licence_allowed

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "web" / "src" / "lib" / "guessr.json"
SKIP = Path(__file__).with_name("guessr_skip.json")
PHOTO_HOSTS = ("https://upload.wikimedia.org/", "https://thumb.wikimedia.org/")
NEIGHBOUR_M = 1000


def metres(a: dict, b: dict) -> float:
    """Distance on the ground between two places, haversine."""
    r = 6_371_000
    p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
    dp, dl = p2 - p1, math.radians(b["lon"] - a["lon"])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def difficulty(neighbours: int, popularity_rank: float) -> str:
    """popularity_rank: 0 most famous .. 1 least.

    Fame counts most for a person guessing on a map; lookalike neighbours add
    up to 2 points (South Mumbai has 20+ spots within 1 km of each other)."""
    score = 4 * popularity_rank + min(neighbours, 20) / 10
    return "easy" if score < 1.6 else "medium" if score < 3.2 else "hard"


def skipped_photos() -> frozenset[str]:
    return frozenset(r["photo"] for r in json.loads(SKIP.read_text()))


def build(
    catalog: dict,
    popularity: dict[str, int] | None = None,
    skip: frozenset[str] = frozenset(),
) -> list[dict]:
    """popularity: Wikipedia language editions per spot (places.jsonl); the
    bundle catalogue doesn't carry it. skip: photo addresses that give the
    answer away or show no place."""
    popularity = popularity or {}
    spots = [
        {"key": k, **v, "popularity": popularity.get(k, v.get("popularity") or 0)}
        for k, v in catalog.items()
        if v.get("precision") != "city" and v.get("photo") and v.get("lat") is not None
    ]
    rounds = []
    by_fame = sorted(spots, key=lambda s: -(s.get("popularity") or 0))
    rank = {s["key"]: i / max(len(by_fame) - 1, 1) for i, s in enumerate(by_fame)}
    for s in spots:
        photo = s["photo"]
        url = photo.get("url") or ""
        if not licence_allowed(photo.get("licence") or "") or not url.startswith(PHOTO_HOSTS):
            continue
        if url in skip:
            continue
        near = sum(1 for o in spots if o is not s and metres(s, o) < NEIGHBOUR_M)
        rounds.append(
            {
                "key": s["key"],
                "name": s["name"],
                "lat": round(s["lat"], 5),
                "lon": round(s["lon"], 5),
                "photo": url,
                "author": (photo.get("author") or "Unknown author")[:120],
                "licence": photo["licence"],
                "source": photo.get("source_url"),
                "neighbours": near,
                "level": difficulty(near, rank[s["key"]]),
            }
        )
    # Two spots can share one photo (Crawford Market stands on D N Road): once is enough.
    once: dict[str, dict] = {}
    for r in sorted(rounds, key=lambda r: r["key"]):
        once.setdefault(r["photo"], r)
    return list(once.values())


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--bundle", default=(ROOT / "api" / "BUNDLE_VERSION").read_text().strip())
    a = p.parse_args(argv)
    catalog = json.loads((ROOT / "bundles" / a.bundle / "catalog.json").read_text())
    places = ROOT / "data" / "processed" / "mumbai" / "places.jsonl"
    popularity = {
        r["wikidata_qid"]: r.get("popularity") or 0
        for r in map(json.loads, places.read_text().splitlines())
        if r.get("wikidata_qid")
    }
    rounds = build(with_covers(catalog), popularity, skipped_photos())
    OUT.write_text(json.dumps(rounds, ensure_ascii=False, indent=1) + "\n")
    levels = {lv: sum(r["level"] == lv for r in rounds) for lv in ("easy", "medium", "hard")}
    print(f"{len(rounds)} rounds written to {OUT.relative_to(ROOT)}: {levels}")


if __name__ == "__main__":
    main()
