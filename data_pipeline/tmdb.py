"""TMDB: posters, cast and new releases.

    make tmdb

1. MATCH: finds each of our productions on TMDB by its IMDb id (or Wikidata
   id). Failing that, by title: only one exact title (and year) match counts.
   A film only matches a TMDB movie and a series only a TMDB TV show,
   so the wrong kind of title can never be linked.
2. POSTERS: stores a link to TMDB's image server (never a copy, ADR-011).
   TRAILERS: the official YouTube trailer's id, played only through
   YouTube's own embed (ADR-011).
3. CAST: the top-billed actors and the directors of each matched title.
4. NEW RELEASES: films now in cinemas in India, which become
   "New title" items in the feed (the weekly run looks for their filming
   spots later).

Output (data/processed/tmdb/): matches, people, credits, releases (.jsonl).
`make db-load` then puts them into Supabase.

The API token (TMDB_API_KEY in .env, the "API Read Access Token") is sent
as a header, so it never appears in a URL, the cache or the logs. Answers
are cached on disk, so a rerun only asks about new titles. The website
shows TMDB's required notice.
"""

from __future__ import annotations

import argparse
import logging
import re
import sys
from collections.abc import Iterable, Sequence
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from data_pipeline.config import PROCESSED_DIR, get_settings
from data_pipeline.http import PoliteClient
from data_pipeline.io import read_jsonl, write_jsonl
from data_pipeline.models import Production, TmdbCredit, TmdbMatch, TmdbPerson

log = logging.getLogger(__name__)

API = "https://api.themoviedb.org/3"
POSTER_BASE = "https://image.tmdb.org/t/p/w342"
OUT_DIR = PROCESSED_DIR / "tmdb"
MAX_CAST = 10
MAX_DIRECTORS = 3
RELEASE_REGIONS = ("IN",)
RELEASE_PAGES = 2
RELEASE_MAX_AGE_DAYS = 60

# Our production type -> the only TMDB kind it may match.
KIND = {"film": "movie", "series": "tv"}


def poster_url(path: Any) -> str | None:
    """'/abc.jpg' -> full https URL on TMDB's image server; anything else -> None."""
    if isinstance(path, str) and path.startswith("/") and "/" not in path[1:] and ".." not in path:
        return POSTER_BASE + path
    return None


def year_of(hit: dict) -> int | None:
    """The release year in a TMDB answer, if it gives a real date."""
    date_text = str(hit.get("release_date") or hit.get("first_air_date") or "")
    return int(date_text[:4]) if re.match(r"(18|19|20)\d\d-", date_text) else None


def pick(found: dict, kind: str) -> dict | None:
    """The first result of the right kind from a /find answer."""
    results = found.get(f"{kind}_results") or []
    return results[0] if results else None


YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
VIDEO_PREFERENCE = ("Trailer", "Teaser", "Clip")


def pick_trailer(answer: dict) -> str | None:
    """The best official YouTube video from a /videos answer: a trailer, else a
    teaser, else a clip. Only official uploads, only real YouTube ids."""
    best = None
    for v in answer.get("results") or []:
        key = v.get("key")
        if (
            v.get("site") != "YouTube"
            or not v.get("official")
            or not isinstance(key, str)
            or not YOUTUBE_ID.match(key)
        ):
            continue
        rank = VIDEO_PREFERENCE.index(v["type"]) if v.get("type") in VIDEO_PREFERENCE else None
        if rank is None:
            continue
        if best is None or rank < best[0]:
            best = (rank, key)
    return best[1] if best else None


def fetch_trailer(client: PoliteClient, prod_type: str, tmdb_id: int) -> str | None:
    kind = "movie" if prod_type == "film" else "tv"
    return pick_trailer(client.get_json(f"{API}/{kind}/{tmdb_id}/videos"))


def find(client: PoliteClient, prod: Production) -> TmdbMatch | None:
    kind = KIND.get(prod.type)
    if not kind or not prod.wikidata_qid:
        return None
    lookups = []
    if prod.imdb_id and prod.imdb_id.startswith("tt"):
        lookups.append((prod.imdb_id, "imdb_id"))
    lookups.append((prod.wikidata_qid, "wikidata_id"))
    for ext_id, source in lookups:
        hit = pick(client.get_json(f"{API}/find/{ext_id}", {"external_source": source}), kind)
        if hit and isinstance(hit.get("id"), int):
            return TmdbMatch(
                production_qid=prod.wikidata_qid,
                tmdb_id=hit["id"],
                poster_url=poster_url(hit.get("poster_path")),
                year=year_of(hit),
            )
    hit = search_exact(client, prod, kind)
    if hit:
        return TmdbMatch(
            production_qid=prod.wikidata_qid,
            tmdb_id=hit["id"],
            poster_url=poster_url(hit.get("poster_path")),
            year=year_of(hit),
        )
    return None


def plain_title(title: str) -> str:
    """'Dharavi (2018 film)' -> 'dharavi': Wikipedia's disambiguation dropped."""
    return (
        re.sub(r"\s*\((?:\d{4} )?(?:[a-z]+ )?(?:film|series|tv series)\)$", "", title, flags=re.I)
        .strip()
        .casefold()
    )


def search_exact(client: PoliteClient, prod: Production, kind: str) -> dict | None:
    """Wikidata has no TMDB link: search by title. Accept only one hit whose
    title is exactly ours (and whose year matches, when we know it), so a
    same-named film can't lend its poster."""
    name = plain_title(prod.title)
    if len(name) < 3:
        return None
    year = re.search(r"\((\d{4})\b", prod.title)
    want = prod.year or (int(year.group(1)) if year else None)
    params = {"query": name}
    if want:
        params["year" if kind == "movie" else "first_air_date_year"] = str(want)
    found = client.get_json(f"{API}/search/{kind}", params).get("results") or []
    date_key, title_keys = (
        ("release_date", ("title", "original_title"))
        if kind == "movie"
        else ("first_air_date", ("name", "original_name"))
    )
    same = [
        r
        for r in found
        if isinstance(r.get("id"), int)
        and any(plain_title(str(r.get(k) or "")) == name for k in title_keys)
        and (not want or str(r.get(date_key) or "").startswith(str(want)))
    ]
    return same[0] if len(same) == 1 else None


def credits_from(
    answer: dict, prod_type: str, tmdb_id: int
) -> tuple[list[TmdbPerson], list[TmdbCredit]]:
    """Top-billed cast and directors from a /credits or /aggregate_credits answer."""
    people: dict[int, TmdbPerson] = {}
    credits: list[TmdbCredit] = []

    def add(person: dict, role: str) -> None:
        pid, name = person.get("id"), (person.get("name") or "").strip()
        if not isinstance(pid, int) or not name:
            return
        people[pid] = TmdbPerson(tmdb_id=pid, name=name)
        credits.append(
            TmdbCredit(
                production_type=prod_type,  # type: ignore[arg-type]
                production_tmdb_id=tmdb_id,
                person_tmdb_id=pid,
                role=role,  # type: ignore[arg-type]
            )
        )

    cast = sorted(answer.get("cast") or [], key=lambda c: c.get("order", 999))
    for c in cast[:MAX_CAST]:
        add(c, "actor")
    directors = []
    for c in answer.get("crew") or []:
        jobs = [c.get("job")] + [j.get("job") for j in c.get("jobs") or []]
        if "Director" in jobs and c.get("id") not in {d.get("id") for d in directors}:
            directors.append(c)
    for d in directors[:MAX_DIRECTORS]:
        add(d, "director")
    return list(people.values()), credits


def fetch_credits(client: PoliteClient, prod_type: str, tmdb_id: int):
    path = (
        f"/movie/{tmdb_id}/credits" if prod_type == "film" else f"/tv/{tmdb_id}/aggregate_credits"
    )
    return credits_from(client.get_json(API + path), prod_type, tmdb_id)


def new_releases(client: PoliteClient, today: date | None = None) -> list[Production]:
    """Films now in cinemas in our regions, released in the last 60 days."""
    today = today or date.today()
    oldest = today - timedelta(days=RELEASE_MAX_AGE_DAYS)
    seen: dict[int, Production] = {}
    for region in RELEASE_REGIONS:
        for page in range(1, RELEASE_PAGES + 1):
            # Not cached: "now playing" changes every week.
            answer = client.get_json(
                f"{API}/movie/now_playing", {"region": region, "page": page}, use_cache=False
            )
            for m in answer.get("results") or []:
                tid, title = m.get("id"), (m.get("title") or "").strip()
                try:
                    released = date.fromisoformat(m.get("release_date") or "")
                except ValueError:
                    continue
                if not isinstance(tid, int) or not title or tid in seen or released < oldest:
                    continue
                ids = client.get_json(f"{API}/movie/{tid}/external_ids")
                seen[tid] = Production(
                    title=title,
                    type="film",
                    year=released.year,
                    tmdb_id=tid,
                    wikidata_qid=ids.get("wikidata_id") or None,
                    imdb_id=ids.get("imdb_id") or None,
                    poster_url=poster_url(m.get("poster_path")),
                    source="tmdb",
                    source_url=f"https://www.themoviedb.org/movie/{tid}",
                )
    return list(seen.values())


# Titles that only reading Wikipedia articles found (extract.py, place_films.py).
ARTICLE_DIRS = ("extract", "place_films")


def our_titles(processed: Path = PROCESSED_DIR) -> list[Production]:
    """Every title we have: Wikidata's, then those only articles found. All of
    them need a poster, not just Wikidata's."""
    prods: dict[str, Production] = {}
    sources = [processed / "wikidata" / "productions.jsonl"]
    sources += [processed / d / "productions.jsonl" for d in ARTICLE_DIRS]
    for path in sources:
        if path.exists():
            for r in read_jsonl(path):
                p = Production.model_validate(r)
                if p.wikidata_qid:
                    prods.setdefault(p.wikidata_qid, p)
    return list(prods.values())


def run(
    client: PoliteClient, productions: Iterable[Production], releases: bool = True
) -> dict[str, int]:
    matches: list[TmdbMatch] = []
    people: dict[int, TmdbPerson] = {}
    credits: list[TmdbCredit] = []
    prods = list(productions)
    for i, prod in enumerate(prods, 1):
        m = find(client, prod)
        if m:
            m = m.model_copy(update={"youtube_id": fetch_trailer(client, prod.type, m.tmdb_id)})
            matches.append(m)
            ps, cs = fetch_credits(client, prod.type, m.tmdb_id)
            people.update({p.tmdb_id: p for p in ps})
            credits.extend(cs)
        if i % 250 == 0:
            log.info("  %d / %d titles checked, %d found", i, len(prods), len(matches))

    out: list[Production] = []
    if releases:
        out = [
            r.model_copy(update={"youtube_id": fetch_trailer(client, "film", r.tmdb_id)})  # type: ignore[arg-type]
            for r in new_releases(client)
        ]
    for r in out:
        ps, cs = fetch_credits(client, "film", r.tmdb_id)  # type: ignore[arg-type]
        people.update({p.tmdb_id: p for p in ps})
        credits.extend(cs)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    counts = {
        "matches": write_jsonl(OUT_DIR / "matches.jsonl", matches),
        "people": write_jsonl(
            OUT_DIR / "people.jsonl", sorted(people.values(), key=lambda p: p.tmdb_id)
        ),
        "credits": write_jsonl(OUT_DIR / "credits.jsonl", credits),
    }
    # Without a releases check, last run's list stays as it was.
    if releases:
        counts["releases"] = write_jsonl(OUT_DIR / "releases.jsonl", out)
    else:
        path = OUT_DIR / "releases.jsonl"
        counts["releases"] = sum(1 for _ in read_jsonl(path)) if path.exists() else 0
    return counts


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--no-releases",
        action="store_true",
        help="Only match our titles (the weekly job's second pass, after article reading).",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    token = get_settings().tmdb_api_key
    if not token.startswith("eyJ"):
        print("Set TMDB_API_KEY in .env to your TMDB 'API Read Access Token' (it starts with eyJ).")
        return 1
    prods = our_titles()
    # TMDB allows about 50 requests a second; we stay well under that.
    with PoliteClient(
        min_interval_s=0.05,
        headers={"Authorization": f"Bearer {token}"},
        auth_host="api.themoviedb.org",
    ) as client:
        counts = run(client, prods, releases=not args.no_releases)
    print(
        f"TMDB: {counts['matches']} of {len(prods)} titles matched, {counts['people']} people, "
        f"{counts['credits']} credits, {counts['releases']} new releases -> {OUT_DIR}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
