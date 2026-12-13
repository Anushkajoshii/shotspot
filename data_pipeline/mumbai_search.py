"""More reference photos for thin spots, found by search (ADR-022, ADR-035).

Accuracy follows coverage: the live model gets 33% of spots with fewer than 5
gallery photos right, and 92% with 20 or more. Commons categories are already
used in full (with subcategories), so for spots with fewer than THIN photos
this searches two more free sources:

  commons-search  Wikimedia Commons full-text search, "<name>" Mumbai: files
                  filed somewhere other than the spot's category
  commons-geo     Commons files whose camera stood within GEO_RADIUS_M of the
                  spot, whatever category they're in (build plan M15)
  openverse       Openverse (WordPress.org), the open-licence image index,
                  which covers Flickr's CC photos. No key: about 200 requests
                  a day are allowed, so MAX_OPENVERSE_REQUESTS stays under that.

Free licences only, the same rule as Commons (no NonCommercial, no
NoDerivatives). A search hit is only a *candidate*: it joins a spot's
references once keypoints match it to a category photo of that spot
(evals.mumbai_labels verify-search). Nothing found by text alone is trusted.

    uv run python -m data_pipeline.mumbai_search [--city hyderabad]
Output: data/raw/search/<spot>/<id>.jpg and data/processed/<city>/search.jsonl
"""

from __future__ import annotations

import argparse
import logging
import time
from collections import Counter
from pathlib import Path

from pydantic import BaseModel

from data_pipeline.commons import licence_allowed, parse_pages, safe_dir_name
from data_pipeline.config import PROCESSED_DIR, RAW_DIR, ROOT, city_by_slug, city_dir
from data_pipeline.http import PoliteClient, RateLimitedError
from data_pipeline.io import read_jsonl, write_jsonl

log = logging.getLogger(__name__)

MUMBAI = PROCESSED_DIR / "mumbai"
OUT = MUMBAI / "search.jsonl"
THIN = 20  # spots with fewer Commons photos than this get searched
PER_SPOT = 20
OPENVERSE_URL = "https://api.openverse.org/v1/images/"
OPENVERSE_LICENCES = "by,by-sa,cc0,pdm"  # what our licence rule allows
MAX_OPENVERSE_REQUESTS = 180
LONG_SIDE = 960
GEO_RADIUS_M = 150
GEO_LIMIT = 50


class Found(BaseModel):
    ref_id: str  # "s<commons page id>" or "o<openverse id>"
    place_key: str
    source: str  # commons-search | commons-geo | openverse:<provider>
    query: str
    url: str
    author: str
    licence: str
    licence_url: str | None = None
    landing_url: str | None = None
    local_path: str | None = None


def openverse_licence(code: str, version: str | None) -> str:
    """Openverse's short codes as the names our licence rule reads."""
    code = (code or "").lower()
    if code == "cc0":
        return "CC0"
    if code == "pdm":
        return "Public domain"
    return f"CC {code.upper()} {version or ''}".strip()


def parse_openverse(results: list[dict], place_key: str, query: str) -> list[Found]:
    out = []
    for r in results:
        provider = (r.get("source") or r.get("provider") or "").lower()
        if provider.startswith("wikimedia"):
            continue  # Commons is searched directly, with its own metadata
        licence = openverse_licence(r.get("license", ""), r.get("license_version"))
        if not licence_allowed(licence) or not r.get("url"):
            continue
        out.append(
            Found(
                ref_id=f"o{r['id']}",
                place_key=place_key,
                source=f"openverse:{provider}",
                query=query,
                url=r["url"],
                author=(r.get("creator") or "Unknown author")[:300],
                licence=licence,
                licence_url=r.get("license_url"),
                landing_url=r.get("foreign_landing_url"),
            )
        )
    return out


def busy_safe_query(
    client: PoliteClient, extra: dict, tries: int = 4, wait_s: float = 20.0
) -> list[dict]:
    """Commons search answers "too busy" as an error inside a normal reply,
    which _query reads as no results. Wait and ask again instead."""
    from data_pipeline.commons import API_URL, THUMB_WIDTH

    params = {
        "action": "query", "format": "json", "formatversion": "2", "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata", "iiurlwidth": str(THUMB_WIDTH),
        "iiextmetadatafilter": "LicenseShortName|LicenseUrl|Artist", **extra,
    }  # fmt: skip
    for attempt in range(tries):
        data = client.get_json(API_URL, params=params)
        err = (data.get("error") or {}).get("code", "")
        if not err:
            return (data.get("query") or {}).get("pages", [])
        if "busy" not in err:
            log.warning("Commons said %s", err)
            return []
        time.sleep(wait_s * (attempt + 1))
    log.warning("Commons search stayed busy; skipped one query")
    return []


def thin_spots(min_photos: int = THIN, base: Path = MUMBAI) -> list[dict]:
    have = Counter(r["place_key"] for r in read_jsonl(base / "photos.jsonl"))
    spots = list(read_jsonl(base / "places.jsonl"))
    return [p for p in spots if have[p["wikidata_qid"]] < min_photos]


def shrink(path: Path) -> None:
    """Flickr originals can be 5 MB; the model needs a few hundred pixels."""
    from PIL import Image, ImageOps

    with Image.open(path) as im:
        img = ImageOps.exif_transpose(im).convert("RGB")
    if max(img.size) > LONG_SIDE:
        img.thumbnail((LONG_SIDE, LONG_SIDE))
    img.save(path, "JPEG", quality=88)


def run(
    per_spot: int = PER_SPOT,
    max_openverse: int = MAX_OPENVERSE_REQUESTS,
    text: bool = True,
    city: str = "mumbai",
) -> dict:
    base, town = city_dir(city), city_by_slug(city).name
    out = base / "search.jsonl"
    spots = thin_spots(base=base)
    known = {f"s{r['commons_id']}" for r in read_jsonl(base / "photos.jsonl")}
    # Earlier finds stay: a released bundle may index them, and their licence
    # records must outlive a search that no longer returns them.
    found: dict[str, Found] = (
        {r["ref_id"]: Found(**r) for r in read_jsonl(out)} if out.exists() else {}
    )
    openverse_calls = 0
    with (
        PoliteClient(min_interval_s=0.2) as commons,
        PoliteClient(min_interval_s=3.5) as openverse,  # under 20 a minute
        PoliteClient(min_interval_s=1.0, max_retries=4, backoff_base_s=5.0) as images,
    ):
        for n, spot in enumerate(spots, 1):
            key, name = spot["wikidata_qid"], spot["name"].split(",")[0]
            q = f'"{name}" {town}'
            pages = [] if not text else busy_safe_query(
                commons,
                {"generator": "search", "gsrsearch": q, "gsrnamespace": "6",
                 "gsrlimit": str(per_spot)},
            )  # fmt: skip
            for p in parse_pages(pages, key):
                rid = f"s{p.commons_id}"
                if rid in known or rid in found:
                    continue
                found[rid] = Found(
                    ref_id=rid, place_key=key, source="commons-search", query=q, url=p.url,
                    author=p.author, licence=p.licence, licence_url=p.licence_url,
                    landing_url=f"https://commons.wikimedia.org/wiki/File:{p.file_name}",
                )  # fmt: skip
            if spot.get("lat") is not None and spot.get("lon") is not None:
                pages = busy_safe_query(
                    commons,
                    {"generator": "geosearch", "ggsprimary": "all",
                     "ggscoord": f"{spot['lat']}|{spot['lon']}",
                     "ggsradius": str(GEO_RADIUS_M), "ggsnamespace": "6",
                     "ggslimit": str(GEO_LIMIT)},
                )  # fmt: skip
                for p in parse_pages(pages, key):
                    rid = f"s{p.commons_id}"
                    if rid in known or rid in found:
                        continue
                    found[rid] = Found(
                        ref_id=rid, place_key=key, source="commons-geo",
                        query=f"{GEO_RADIUS_M} m of {spot['lat']:.5f},{spot['lon']:.5f}",
                        url=p.url, author=p.author, licence=p.licence,
                        licence_url=p.licence_url,
                        landing_url=f"https://commons.wikimedia.org/wiki/File:{p.file_name}",
                    )  # fmt: skip
            if openverse_calls < max_openverse:
                q = f"{name} {town}"
                try:
                    data = openverse.get_json(
                        OPENVERSE_URL,
                        params={"q": q, "license": OPENVERSE_LICENCES, "page_size": "20"},
                    )
                    openverse_calls += 1
                    for f in parse_openverse(data.get("results", []), key, q):
                        found.setdefault(f.ref_id, f)
                except RateLimitedError as err:
                    log.warning("Openverse asked us to stop for now: %s", err)
                    openverse_calls = max_openverse
            if n % 20 == 0:
                log.info("%d/%d spots searched, %d candidates", n, len(spots), len(found))
        failed = 0
        for f in found.values():
            dest = RAW_DIR / "search" / safe_dir_name(f.place_key) / f"{f.ref_id}.jpg"
            try:
                if not dest.exists():
                    images.download(f.url, dest)
                    shrink(dest)
                f.local_path = str(dest.relative_to(ROOT))
            except Exception as err:  # one bad file shouldn't stop the run
                failed += 1
                dest.unlink(missing_ok=True)
                log.warning("Skipped %s: %s", f.ref_id, type(err).__name__)
    rows = [f.model_dump() for f in found.values() if f.local_path]
    write_jsonl(out, rows)
    by_source = Counter(r["source"].split(":")[0] for r in rows)
    return {"spots": len(spots), "photos": len(rows), "failed": failed,
            "openverse_requests": openverse_calls, **by_source}  # fmt: skip


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--per-spot", type=int, default=PER_SPOT)
    p.add_argument("--max-openverse", type=int, default=MAX_OPENVERSE_REQUESTS)
    p.add_argument("--no-text", action="store_true", help="skip Commons text search (done before)")
    p.add_argument("--city", default="mumbai", help="a wave-2 city slug (ADR-035)")
    a = p.parse_args(argv)
    print(run(a.per_spot, a.max_openverse, text=not a.no_text, city=a.city))


if __name__ == "__main__":
    main()
