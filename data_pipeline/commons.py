"""Reference photos of each place from Wikimedia Commons, with author and licence.

For every area- or spot-level place we look at its main photo (Wikidata P18)
and the files in its Commons category (P373), or in "Name, City" when
that one is empty, plus its subcategories when there are few files. We keep only freely licensed
photos (CC0, public domain, CC BY, CC BY-SA), record who took them and under
which licence, and download an 800 px version for training and display.

City-level places ("Mumbai") are skipped: a photo of "a city" can't teach the
model a spot.

Run it:  uv run python -m data_pipeline.commons --max-per-place 30
Output:  data/raw/photos/<place>/<id>.jpg and data/processed/photos.jsonl
"""

from __future__ import annotations

import argparse
import html
import json
import logging
import re
import time
from collections.abc import Iterable, Sequence
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from data_pipeline.config import PROCESSED_DIR, RAW_DIR, ROOT
from data_pipeline.http import PoliteClient, RateLimitedError
from data_pipeline.io import read_jsonl, write_jsonl
from data_pipeline.models import Photo, Place

log = logging.getLogger(__name__)

API_URL = "https://commons.wikimedia.org/w/api.php"
# 800 px is plenty for the model (it works at 224 px) and for display, and nearly
# every photo has a thumbnail this size. Originals are throttled hard for bots.
THUMB_WIDTH = 800
MAX_DEFERRED_WAIT_S = 20 * 60
ALLOWED_MIME = {"image/jpeg", "image/png"}
MIN_SIDE_PX = 400
TAG_RE = re.compile(r"<[^>]+>")
# The "Try a sample" photos on the home page are never used as reference
# photos, so the demo tests the model on photos it hasn't seen.
SAMPLES_FILE = ROOT / "web" / "src" / "lib" / "samples.json"
SAMPLE_IDS = frozenset(int(s["commons_id"]) for s in json.loads(SAMPLES_FILE.read_text()))


def licence_allowed(short_name: str) -> bool:
    """Free licences only. No NonCommercial, no NoDerivatives."""
    name = short_name.strip().lower().replace("-", " ")
    if not name or " nc" in f" {name}" or " nd" in f" {name}":
        return False
    return name.startswith(("cc0", "cc by", "cc zero", "public domain", "pd")) or name in {
        "no restrictions",
        "attribution",
        "attribution share alike",
    }


def clean_html(text: str) -> str:
    return " ".join(html.unescape(TAG_RE.sub(" ", text)).split())


EMAIL_RE = re.compile(r"<?\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b>?")
ASSUMED_RE = re.compile(
    r"^No machine-readable author provided\. (.+?) assumed \(based on copyright claims\)\.?$"
)
MAX_CREDIT = 120


def clean_author(text: str) -> str:
    """A short, tidy photo credit that never repeats anyone's email address.

    Commons "Artist" fields are free text. Some include the photographer's
    email, talk-page links or a paragraph of licence wording. The full credit
    stays one click away on the Commons file page we link to.
    """
    s = EMAIL_RE.sub(" ", text)
    s = s.replace("( talk )", " ").replace("~commonswiki", "")
    s = " ".join(s.split())
    if m := ASSUMED_RE.match(s):
        s = m.group(1)
    s = s.strip(" ,;:-")
    if len(s) > MAX_CREDIT:
        s = s[:MAX_CREDIT].rsplit(" ", 1)[0].rstrip(" ,;:-(") + "…"
    return s


def strip_tracking(url: str) -> str:
    """Drop utm_* tracking parameters that Commons adds to file URLs."""
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query) if not k.startswith("utm_")]
    return urlunsplit(parts._replace(query=urlencode(query)))


def _meta(ext: dict, key: str) -> str:
    return str((ext.get(key) or {}).get("value", ""))


# Files that are about a place but don't show it: they taught the model to
# match "plaque" to "plaque" or "contact sheet" to "contact sheet"
# (docs/failures.md, section 2).
NOT_THE_PLACE = re.compile(
    r"plaque|inscription|signboard|contact[ _-]?sheet|\bmap\b|floor[ _-]?plan|\bplan of\b|"
    r"diagram|document|letter|ticket|logo|coat[ _-]of[ _-]arms|stamp|postcard|poster|"
    r"banknote|coin|\bnotice\b|brochure|newspaper|scan of|blueprint|\bseal\b",
    re.I,
)


def shows_the_place(file_name: str) -> bool:
    return not NOT_THE_PLACE.search(file_name.rsplit(".", 1)[0].replace("_", " "))


def parse_pages(pages: Iterable[dict], place_key: str) -> list[Photo]:
    photos = []
    for page in pages:
        if not shows_the_place(page.get("title", "")) or int(page.get("pageid", 0)) in SAMPLE_IDS:
            continue
        info = (page.get("imageinfo") or [None])[0]
        if not info or info.get("mime") not in ALLOWED_MIME:
            continue
        if min(info.get("width", 0), info.get("height", 0)) < MIN_SIDE_PX:
            continue
        ext = info.get("extmetadata") or {}
        licence = _meta(ext, "LicenseShortName")
        if not licence_allowed(licence):
            continue
        author = clean_author(clean_html(_meta(ext, "Artist"))) or "Unknown author"
        photos.append(
            Photo(
                place_key=place_key,
                url=strip_tracking(info.get("thumburl") or info["url"]),
                file_name=page["title"].removeprefix("File:"),
                author=author[:300],
                licence=licence,
                licence_url=_meta(ext, "LicenseUrl") or None,
                commons_id=int(page["pageid"]),
                width=info.get("width"),
                height=info.get("height"),
            )
        )
    return photos


def _query(client: PoliteClient, extra: dict) -> list[dict]:
    params = {
        "action": "query",
        "format": "json",
        "formatversion": "2",
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "iiurlwidth": str(THUMB_WIDTH),
        "iiextmetadatafilter": "LicenseShortName|LicenseUrl|Artist",
        **extra,
    }
    data = client.get_json(API_URL, params=params)
    return (data.get("query") or {}).get("pages", [])


# Wikidata's Commons category (P373) is sometimes wrong or empty: Marine Drive's
# says "Marine Drive" (no files) while its photos are in "Marine Drive, Mumbai".
# And many photos sit one level down ("Sunsets at the Marine Drive, Mumbai").
SUBCATEGORY_SKIP = re.compile(
    r"replica|\bmodels?\b|miniature|\bin art\b|painting|drawing|engraving|illustration|"
    r"\bmaps?\b|\bplans?\b|logo|stamp|postcard|\bcoins?\b|banknote|\bpeople\b|portrait|"
    r"\bin popular culture\b|\bvisits?\b|\bcrowds?\b|"
    # People and happenings filed under a place, not the place itself.
    r"burials|\bgraves?\b|alumni|faculty|students|staff|employees|professors|\bmembers\b|"
    r"\bevents?\b|concerts?|\bawards?\b|ceremon|festival|exhibitions?|"
    r"collections? of|objects|artworks|\bpeople\b|\bmen\b|\bwomen\b",
    re.I,
)
MAX_SUBCATEGORIES = 8


def _category_sizes(client: PoliteClient, names: Sequence[str]) -> dict[str, tuple[int, int]]:
    """Category name -> (files, subcategories); missing categories are left out."""
    data = client.get_json(
        API_URL,
        params={"action": "query", "format": "json", "formatversion": "2", "prop": "categoryinfo",
                "titles": "|".join(f"Category:{n}" for n in names)},
    )  # fmt: skip
    out = {}
    for page in (data.get("query") or {}).get("pages", []):
        info = page.get("categoryinfo")
        if info and not page.get("missing"):
            out[page["title"].removeprefix("Category:")] = (
                info.get("files", 0),
                info.get("subcats", 0),
            )
    return out


def _subcategories(client: PoliteClient, name: str) -> list[str]:
    data = client.get_json(
        API_URL,
        params={"action": "query", "format": "json", "formatversion": "2",
                "list": "categorymembers", "cmtitle": f"Category:{name}", "cmtype": "subcat",
                "cmlimit": "50"},
    )  # fmt: skip
    titles = [
        m["title"].removeprefix("Category:")
        for m in (data.get("query") or {}).get("categorymembers", [])
    ]
    return [t for t in titles if not SUBCATEGORY_SKIP.search(t)][:MAX_SUBCATEGORIES]


def _stem(name: str) -> str:
    """'Holy Cross Cemetery (Culver City)' -> 'holy cross cemetery'."""
    return re.sub(r"\s*\(.*?\)|,.*$", "", name).replace("_", " ").strip().lower()


def mentions_place(subcategory: str, place: Place, parent: str) -> bool:
    """A subcategory named after the place ("Interior of the Taj Mahal") is about
    it; one named after a person or an event filed there ("James Caan",
    "The Vortex Dome") usually isn't."""
    sub = subcategory.replace("_", " ").lower()
    return any(n and n in sub for n in {_stem(place.name), _stem(parent)})


def categories_for(client: PoliteClient, place: Place, need: int) -> list[str]:
    """The Commons categories to take photos from, best first.

    Wikidata's category if it has files, else "Name, City" or "Name (City)".
    When those hold fewer than `need` files, their subcategories too.
    """
    candidates = list(dict.fromkeys(
        c for c in (place.commons_category, f"{place.name}, {place.city}",
                    f"{place.name} ({place.city})") if c
    ))  # fmt: skip
    sizes = _category_sizes(client, candidates)
    chosen = [c for c in candidates if sizes.get(c, (0, 0))[0] > 0]
    if not chosen:  # only subcategories (or nothing): start from the first that exists
        chosen = [c for c in candidates if sum(sizes.get(c, (0, 0))) > 0][:1]
    files = sum(sizes[c][0] for c in chosen)
    if files < need:
        for c in list(chosen):
            if sizes[c][1]:
                chosen += [
                    s
                    for s in _subcategories(client, c)
                    if s not in chosen and mentions_place(s, place, c)
                ]
    return chosen


def photos_for_place(client: PoliteClient, place: Place, limit: int) -> list[Photo]:
    pages: list[dict] = []
    if place.image:
        pages += _query(client, {"titles": f"File:{place.image}"})
    for category in categories_for(client, place, need=limit):
        pages += _query(
            client,
            {
                "generator": "categorymembers",
                "gcmtitle": f"Category:{category}",
                "gcmtype": "file",
                "gcmlimit": str(min(limit * 2, 100)),
            },
        )
        if len(pages) >= limit * 2:
            break
    seen: set[int] = set()
    unique = []
    for photo in parse_pages(pages, place.key):
        if photo.commons_id not in seen:
            seen.add(photo.commons_id)
            unique.append(photo)
    return unique[:limit]


def safe_dir_name(key: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.@,-]", "_", key)[:120]


def run(
    places_file: Path, max_per_place: int, download: bool = True, out: Path | None = None
) -> dict[str, int]:
    places = [Place(**r) for r in read_jsonl(places_file)]
    targets = [p for p in places if p.precision != "city"]
    log.info("%d of %d places have Commons photos to look at", len(targets), len(places))
    all_photos: list[Photo] = []
    deferred: list[tuple[Photo, Path]] = []
    failed = 0
    # Wikimedia throttles image downloads hard. Go one at a time; when told to
    # slow down, back off (5s, 15s, 45s...). When told to wait minutes, stop
    # asking that server, queue the photo, and come back once the wait is over.
    # The photo-info API is happy with quick serial requests; only the image
    # server needs the slow pace, so each gets its own client.
    out = out or PROCESSED_DIR / "photos.jsonl"

    def save() -> int:
        done = [p for p in all_photos if p.local_path] if download else all_photos
        return write_jsonl(out, done)

    with (
        PoliteClient(min_interval_s=0.2) as api,
        PoliteClient(min_interval_s=1.0, max_retries=5, backoff_base_s=5.0) as client,
    ):

        def fetch(photo: Photo, dest: Path) -> bool:
            client.download(photo.url, dest)
            photo.local_path = str(dest.relative_to(ROOT))
            return True

        for n, place in enumerate(targets, 1):
            photos = photos_for_place(api, place, max_per_place)
            if download:
                for photo in photos:
                    dest = RAW_DIR / "photos" / safe_dir_name(place.key) / f"{photo.commons_id}.jpg"
                    try:
                        fetch(photo, dest)
                    except RateLimitedError:
                        deferred.append((photo, dest))
                    except Exception as err:  # one bad file shouldn't stop the run
                        failed += 1
                        log.warning("Skipped %s: %s", photo.file_name, err)
            all_photos.extend(photos)
            if n % 25 == 0:
                save()  # a checkpoint, so a crash or stop loses nothing
                log.info(
                    "%d/%d places, %d photos, %d queued for later",
                    n,
                    len(targets),
                    len(all_photos),
                    len(deferred),
                )

        if deferred:
            hosts = {httpx.URL(p.url).host for p, _ in deferred}
            wait = max(client.wait_needed(h) for h in hosts)
            if wait <= MAX_DEFERRED_WAIT_S:
                log.info("Waiting %.0f min to fetch %d queued photos", wait / 60, len(deferred))
                time.sleep(wait)
                for photo, dest in deferred:
                    try:
                        fetch(photo, dest)
                    except Exception as err:
                        failed += 1
                        log.warning("Skipped %s: %s", photo.file_name, err)
            else:
                failed += len(deferred)
                log.warning(
                    "Server asked for a %.0f min wait; %d photos not fetched. "
                    "Run again later: finished files are kept.",
                    wait / 60,
                    len(deferred),
                )

    written = save()
    return {"places": len(targets), "photos": written, "not_fetched": failed}


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    default_places = PROCESSED_DIR / "places_merged.jsonl"
    if not default_places.exists():
        default_places = PROCESSED_DIR / "wikidata" / "places.jsonl"
    parser.add_argument("--places", type=Path, default=default_places)
    parser.add_argument("--max-per-place", type=int, default=30)
    parser.add_argument("--no-download", action="store_true", help="Only save the list.")
    parser.add_argument("--out", type=Path, help="write here instead of photos.jsonl (top-ups)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    counts = run(args.places, args.max_per_place, download=not args.no_download, out=args.out)
    print("Done:", ", ".join(f"{k}={v}" for k, v in counts.items()))


if __name__ == "__main__":
    main()
