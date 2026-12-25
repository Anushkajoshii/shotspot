"""Load the catalogue into Supabase: places, productions, people, shots, photos.

The website's Near Me, Explore, trails and feed read from these tables
(db/migrations), so this is what makes them show something.

    make db-load            # load or refresh (safe to run any time)
    make db-load ARGS=--dry-run

How it works:
- Reads the pipeline's output files and checks every record with the same
  Pydantic models the pipeline writes with. Records that link to something
  missing (a shot at an unknown place, a credit for an unknown person) are
  dropped and counted, never guessed.
- Everything goes into Postgres in ONE transaction: a run either lands fully
  or not at all.
- Upserts by Wikidata ID (and Commons ID for photos), so running it again
  updates rows instead of duplicating them. `added_at` is never changed on
  an update, so the "New on ShotSpot" feed only shows things that are new.
- Uses SUPABASE_DB_URL (server only). Never prints it; errors show their
  type only, because a message can contain parts of the connection string.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from data_pipeline.aliases import NICKNAMES, better_title, split_title
from data_pipeline.commons import clean_author
from data_pipeline.config import CITIES, PROCESSED_DIR, ROOT
from data_pipeline.io import read_jsonl
from data_pipeline.models import (
    Credit,
    Person,
    Photo,
    Place,
    Production,
    Shot,
    TmdbCredit,
    TmdbMatch,
    TmdbPerson,
)

WIKIDATA_DIR = PROCESSED_DIR / "wikidata"
TMDB_DIR = PROCESSED_DIR / "tmdb"
ARTICLE_DIRS = (
    "extract",
    "place_films",
    "place_films_hi",
    "place_films_mr",
    "place_films_gu",
)  # spots read from Wikipedia articles
CITY_NAMES = {c.name for c in CITIES}
COVERS = ROOT / "api" / "covers.json"
MIN_PLACE = 0.5  # CLIP "shows a place" score, as evals/mumbai_labels.py


@dataclass
class Catalog:
    places: list[Place] = field(default_factory=list)
    productions: list[Production] = field(default_factory=list)
    people: list[Person] = field(default_factory=list)
    credits: list[Credit] = field(default_factory=list)
    shots: list[Shot] = field(default_factory=list)
    photos: list[Photo] = field(default_factory=list)
    # From TMDB (data_pipeline/tmdb.py): new releases with no Wikidata entry,
    # TMDB people and their credits.
    releases: list[Production] = field(default_factory=list)
    tmdb_people: list[TmdbPerson] = field(default_factory=list)
    tmdb_credits: list[TmdbCredit] = field(default_factory=list)
    # Grounded article mentions of places we don't know yet: for the review queue.
    queued: list[dict] = field(default_factory=list)
    # Every title we know of, filmed here or not: the review tool offers these.
    every_title: list[Production] = field(default_factory=list)
    dropped: dict[str, int] = field(default_factory=dict)

    def drop(self, what: str, n: int = 1) -> None:
        if n:
            self.dropped[what] = self.dropped.get(what, 0) + n


def _read(path: Path, model, catalog: Catalog, name: str) -> list:
    if not path.exists():
        return []
    out = []
    for row in read_jsonl(path):
        try:
            out.append(model.model_validate(row))
        except ValidationError:
            catalog.drop(f"{name}: invalid record")
    return out


def read_catalog(processed: Path = PROCESSED_DIR, also: frozenset[str] = frozenset()) -> Catalog:
    """Read and cross-check the pipeline's files. Pure: no database.

    also: Wikidata ids of titles to keep even with no spot in these files."""
    wd = processed / "wikidata"
    c = Catalog()
    places = _read(processed / "places_merged.jsonl", Place, c, "places")
    # One row per place; Supabase keys places by Wikidata ID.
    seen: set[str] = set()
    for p in places:
        if not p.wikidata_qid:
            c.drop("places: no Wikidata ID")
        elif p.wikidata_qid in seen:
            c.drop("places: duplicate")
        else:
            seen.add(p.wikidata_qid)
            c.places.append(p)
    place_keys = {p.key for p in c.places}

    prods = {
        p.wikidata_qid: p
        for p in _read(wd / "productions.jsonl", Production, c, "productions")
        if p.wikidata_qid
    }
    # Titles that only article reading found spots for (extract.py reads film
    # articles, place_films.py reads place articles).
    for d in ARTICLE_DIRS:
        for p in _read(processed / d / "productions.jsonl", Production, c, "article titles"):
            if p.wikidata_qid:
                prods.setdefault(p.wikidata_qid, p)
    _add_tmdb(c, prods, processed / "tmdb")
    c.productions = list(prods.values())

    titles = set(prods) | {r.wikidata_qid for r in c.releases if r.wikidata_qid}
    pairs: set[tuple[str, str]] = set()
    for s in _read(wd / "shots.jsonl", Shot, c, "shots"):
        if s.place_key in place_keys and s.production_qid in prods:
            c.shots.append(s)
            pairs.add((s.production_qid, s.place_key))
        else:
            c.drop("shots: unknown place or production")
    # Spots found in articles. Wikidata wins a tie, then film articles.
    article_shots = [
        s
        for d in ARTICLE_DIRS
        for s in _read(processed / d / "shots.jsonl", Shot, c, "article shots")
    ]
    for s in article_shots:
        if s.place_key not in place_keys or s.production_qid not in titles:
            c.drop("article shots: unknown place or title")
        elif (s.production_qid, s.place_key) in pairs:
            c.drop("article shots: already known")
        else:
            c.shots.append(s)
            pairs.add((s.production_qid, s.place_key))

    # Mumbai only (ADR-024): a title stays only if it was filmed at a place we
    # load. New TMDB releases with no known spot don't belong here either.
    filmed = {s.production_qid for s in c.shots} | also
    c.every_title = list(prods.values())
    c.drop("productions: no spot in our cities", sum(q not in filmed for q in prods))
    prods = {q: p for q, p in prods.items() if q in filmed}
    for q, p in prods.items():
        title, year = split_title(p.title)
        prods[q] = p.model_copy(update={"title": title, "year": p.year or year})
    _add_names(prods, processed / "aliases" / "aliases.jsonl")
    _add_place_names(c.places, processed / "aliases" / "places.jsonl")
    c.productions = list(prods.values())
    c.drop("tmdb releases: no spot in our cities", len(c.releases))
    c.releases = []
    on_tmdb = {(p.type, p.tmdb_id) for p in c.productions if p.tmdb_id is not None}
    c.tmdb_credits = [
        x for x in c.tmdb_credits if (x.production_type, x.production_tmdb_id) in on_tmdb
    ]
    cast = {x.person_tmdb_id for x in c.tmdb_credits}
    c.tmdb_people = [x for x in c.tmdb_people if x.tmdb_id in cast]

    # Cast from the city step, plus cast fetched later for article titles.
    credit_dirs = (wd, processed / "credits")
    people = {
        p.wikidata_qid: p
        for d in credit_dirs
        for p in _read(d / "people.jsonl", Person, c, "people")
        if p.wikidata_qid
    }
    used: set[str] = set()
    seen_credits: set[tuple[str, str, str]] = set()
    for cr in (cr for d in credit_dirs for cr in _read(d / "credits.jsonl", Credit, c, "credits")):
        if (cr.production_qid, cr.person_qid, cr.role) in seen_credits:
            continue
        seen_credits.add((cr.production_qid, cr.person_qid, cr.role))
        if cr.production_qid in prods and cr.person_qid in people:
            c.credits.append(cr)
            used.add(cr.person_qid)
        else:
            c.drop("credits: unknown production or person")
    # Only people credited on a loaded production; nobody else is stored.
    c.people = [people[q] for q in sorted(used)]

    known_titles = {p.wikidata_qid: p.title for p in c.every_title}
    unmatched = processed / "extract" / "unmatched.jsonl"
    for u in read_jsonl(unmatched) if unmatched.exists() else []:
        title = known_titles.get(u.get("production_qid", ""))
        if u.get("city") and u["city"] not in CITY_NAMES:
            c.drop("article mentions: another city")
            continue
        if not title or not u.get("place_text"):
            c.drop("article mentions: unknown title")
            continue
        note = f'{u.get("scene") or ""} | "{u.get("quote", "")}"'.strip(" |")[:1000]
        c.queued.append({"production_text": title[:200], "place_text": u["place_text"][:200],
                         "city": (u.get("city") or None), "link": u.get("source_url"),
                         "note": note or None})  # fmt: skip

    commons: set[int] = set()
    # The Mumbai collection's Commons photos too (ADR-022), for spots only it
    # has: only those CLIP says show a place, not people (evals/scene_filter.py).
    scene_file = processed / "mumbai" / "labels" / "scene.json"
    scene = json.loads(scene_file.read_text()) if scene_file.exists() else {}
    mumbai = [
        ph
        for ph in _read(processed / "mumbai" / "photos.jsonl", Photo, c, "photos")
        if scene.get(ph.local_path or "", 0.0) >= MIN_PLACE
    ]
    for ph in [*_read(processed / "photos.jsonl", Photo, c, "photos"), *mumbai]:
        if ph.place_key not in place_keys:
            c.drop("photos: unknown place")
        elif ph.commons_id in commons:
            c.drop("photos: same Commons file at a second place")
        else:
            commons.add(ph.commons_id)
            c.photos.append(ph)
    return c


def one_title(qid: str, processed: Path = PROCESSED_DIR) -> Catalog:
    """Just this title with its poster and cast, ready for load(). No spots."""
    c = read_catalog(processed, also=frozenset({qid}))
    out = Catalog(productions=[p for p in c.productions if p.wikidata_qid == qid])
    out.credits = [x for x in c.credits if x.production_qid == qid]
    cast = {x.person_qid for x in out.credits}
    out.people = [p for p in c.people if p.wikidata_qid in cast]
    on_tmdb = {(p.type, p.tmdb_id) for p in out.productions if p.tmdb_id is not None}
    out.tmdb_credits = [
        x for x in c.tmdb_credits if (x.production_type, x.production_tmdb_id) in on_tmdb
    ]
    tmdb_cast = {x.person_tmdb_id for x in out.tmdb_credits}
    out.tmdb_people = [p for p in c.tmdb_people if p.tmdb_id in tmdb_cast]
    return out


def _add_names(prods: dict[str, Production], path: Path) -> None:
    """The names people know a title by, so Ask finds it (data_pipeline/aliases.py)."""
    for row in read_jsonl(path) if path.exists() else []:
        if p := prods.get(row.get("wikidata_qid", "")):
            title = better_title(p.title, row.get("article"))
            names = [n for n in dict.fromkeys([p.title, *row["names"]]) if n != title]
            prods[p.wikidata_qid] = p.model_copy(update={"title": title, "aliases": names})


def _add_place_names(places: list[Place], path: Path) -> None:
    """ "CST" for Chhatrapati Shivaji Maharaj Terminus, "BKC" and so on."""
    names = {r["wikidata_qid"]: r["names"] for r in read_jsonl(path)} if path.exists() else {}
    for i, p in enumerate(places):
        if found := names.get(p.wikidata_qid or ""):
            found = [*NICKNAMES.get(p.name, []), *found]
            other = [n for n in dict.fromkeys(found) if n != p.name]
            places[i] = p.model_copy(update={"aliases": other})


def _add_tmdb(c: Catalog, prods: dict[str, Production], tmdb_dir: Path) -> None:
    """Posters and TMDB ids onto our productions; new releases; TMDB cast."""
    taken: set[tuple[str, int]] = set()  # (type, tmdb_id): one production each

    def claim(
        p: Production,
        tmdb_id: int,
        poster: str | None,
        trailer: str | None = None,
        year: int | None = None,
    ) -> Production:
        if (p.type, tmdb_id) in taken:
            c.drop("tmdb: two titles matched the same TMDB entry")
            return p
        taken.add((p.type, tmdb_id))
        return p.model_copy(
            update={
                "tmdb_id": tmdb_id,
                "poster_url": poster or p.poster_url,
                "youtube_id": trailer or p.youtube_id,
                # A year in our own title ("Bala (2019 film)") beats TMDB's.
                "year": p.year or split_title(p.title)[1] or year,
            }
        )

    for m in _read(tmdb_dir / "matches.jsonl", TmdbMatch, c, "tmdb matches"):
        if m.production_qid in prods:
            prods[m.production_qid] = claim(
                prods[m.production_qid], m.tmdb_id, m.poster_url, m.youtube_id, m.year
            )
        else:
            c.drop("tmdb: match for an unknown title")

    for r in _read(tmdb_dir / "releases.jsonl", Production, c, "tmdb releases"):
        if r.tmdb_id is None:
            c.drop("tmdb: release without a TMDB id")
        elif r.wikidata_qid in prods:
            # Already known from Wikidata: just add the poster and id there.
            existing = prods[r.wikidata_qid]  # type: ignore[index]
            if existing.tmdb_id is None:
                prods[r.wikidata_qid] = claim(existing, r.tmdb_id, r.poster_url, r.youtube_id)  # type: ignore[index]
        elif (r.type, r.tmdb_id) in taken:
            c.drop("tmdb: release already matched")
        else:
            taken.add((r.type, r.tmdb_id))
            c.releases.append(r)

    people = {p.tmdb_id: p for p in _read(tmdb_dir / "people.jsonl", TmdbPerson, c, "tmdb people")}
    used: set[int] = set()
    for cr in _read(tmdb_dir / "credits.jsonl", TmdbCredit, c, "tmdb credits"):
        if (cr.production_type, cr.production_tmdb_id) in taken and cr.person_tmdb_id in people:
            c.tmdb_credits.append(cr)
            used.add(cr.person_tmdb_id)
        else:
            c.drop("tmdb credits: unknown title or person")
    c.tmdb_people = [people[i] for i in sorted(used)]


# ---- Database ---------------------------------------------------------------

STAGING = """
create temp table if not exists _places (
    name text, wikidata_qid text, city text, country text, lat float8, lon float8,
    "precision" text, commons_category text, popularity int, source text, source_url text,
    aliases text[]);
create temp table if not exists _productions (
    title text, type text, year int, wikidata_qid text, tmdb_id int, imdb_id text,
    poster_url text, youtube_id text, source text, source_url text,
    aliases text[]);
create temp table if not exists _releases (like _productions);
create temp table if not exists _tmdb_people (tmdb_id int, name text);
create temp table if not exists _tmdb_credits (
    production_type text, production_tmdb_id int, person_tmdb_id int, role text);
create temp table if not exists _people (name text, wikidata_qid text, tmdb_id int, source text);
create temp table if not exists _credits (production_qid text, person_qid text, role text);
create temp table if not exists _shots (
    production_qid text, place_qid text, scene_note text, confidence real, status text,
    source text, source_url text);
create temp table if not exists _queued (
    production_text text, place_text text, city text, link text, note text);
create temp table if not exists _photos (
    place_qid text, url text, author text, licence text, licence_url text,
    commons_id bigint, source_url text);
truncate _places, _productions, _releases, _tmdb_people, _tmdb_credits, _people, _credits,
    _shots, _photos, _queued;
"""

# Each statement returns one row per touched record: true = inserted, false = updated.
UPSERTS = {
    "places": """
        insert into places (name, wikidata_qid, city, country, geom, "precision",
                            commons_category, popularity, source, source_url, aliases)
        select name, wikidata_qid, city, country,
               st_setsrid(st_makepoint(lon, lat), 4326)::geography, "precision",
               commons_category, popularity, source, source_url, coalesce(aliases, '{}')
        from _places
        on conflict (wikidata_qid) do update set
            name = excluded.name, city = excluded.city, country = excluded.country,
            geom = excluded.geom, "precision" = excluded."precision",
            commons_category = excluded.commons_category, popularity = excluded.popularity,
            source_url = excluded.source_url,
            aliases = case when excluded.aliases = '{}' then places.aliases
                           else excluded.aliases end
        where (places.name, places.city, places.country, places.geom::text, places."precision",
               places.commons_category, places.popularity, places.source_url,
               places.aliases)
              is distinct from
              (excluded.name, excluded.city, excluded.country, excluded.geom::text,
               excluded."precision", excluded.commons_category, excluded.popularity,
               excluded.source_url,
               case when excluded.aliases = '{}' then places.aliases else excluded.aliases end)
        returning xmax = 0""",
    "productions": """
        insert into productions (title, type, year, wikidata_qid, tmdb_id, imdb_id,
                                 poster_url, youtube_id, source, source_url, aliases)
        select title, type, year, wikidata_qid, tmdb_id, imdb_id, poster_url, youtube_id, source,
               source_url, coalesce(aliases, '{}')
        from _productions
        on conflict (wikidata_qid) do update set
            title = excluded.title, type = excluded.type,
            year = coalesce(excluded.year, productions.year),
            imdb_id = coalesce(excluded.imdb_id, productions.imdb_id),
            tmdb_id = coalesce(productions.tmdb_id, excluded.tmdb_id),
            poster_url = coalesce(excluded.poster_url, productions.poster_url),
            youtube_id = coalesce(excluded.youtube_id, productions.youtube_id),
            source_url = excluded.source_url,
            -- Names already known stay when this run has none.
            aliases = case when excluded.aliases = '{}' then productions.aliases
                           else excluded.aliases end
        where (productions.title, productions.type, productions.year, productions.source_url,
               productions.imdb_id, productions.tmdb_id, productions.poster_url,
               productions.youtube_id, productions.aliases)
              is distinct from
              (excluded.title, excluded.type, coalesce(excluded.year, productions.year),
               excluded.source_url,
               coalesce(excluded.imdb_id, productions.imdb_id),
               coalesce(productions.tmdb_id, excluded.tmdb_id),
               coalesce(excluded.poster_url, productions.poster_url),
               coalesce(excluded.youtube_id, productions.youtube_id),
               case when excluded.aliases = '{}' then productions.aliases
                    else excluded.aliases end)
        returning xmax = 0""",
    # New releases from TMDB that Wikidata doesn't know yet, keyed by TMDB id.
    "releases": """
        insert into productions (title, type, year, wikidata_qid, tmdb_id, imdb_id, poster_url,
                                 youtube_id, source, source_url)
        select r.title, r.type, r.year,
               -- keep the Wikidata id unless another title already has it
               case when exists (select 1 from productions o where o.wikidata_qid = r.wikidata_qid)
                    then null else r.wikidata_qid end,
               r.tmdb_id, r.imdb_id, r.poster_url, r.youtube_id, r.source, r.source_url
        from _releases r
        on conflict (type, tmdb_id) do update set
            title = excluded.title, year = excluded.year,
            wikidata_qid = coalesce(productions.wikidata_qid, excluded.wikidata_qid),
            poster_url = coalesce(excluded.poster_url, productions.poster_url),
            youtube_id = coalesce(excluded.youtube_id, productions.youtube_id)
        where (productions.title, productions.year, productions.poster_url,
               productions.wikidata_qid, productions.youtube_id)
              is distinct from
              (excluded.title, excluded.year, coalesce(excluded.poster_url, productions.poster_url),
               coalesce(productions.wikidata_qid, excluded.wikidata_qid),
               coalesce(excluded.youtube_id, productions.youtube_id))
        returning xmax = 0""",
    "people": """
        insert into people (name, wikidata_qid, tmdb_id, source, source_url)
        select name, wikidata_qid, tmdb_id, source,
               'https://www.wikidata.org/wiki/' || wikidata_qid
        from _people
        on conflict (wikidata_qid) do update set name = excluded.name
        where people.name is distinct from excluded.name
        returning xmax = 0""",
    # A TMDB person is the same as one of ours only when the name matches AND
    # both are credited on the same title. Never by name alone.
    "people_tmdb_linked": """
        update people set tmdb_id = m.tmdb_id
        from (
            select distinct on (tp.tmdb_id) tp.tmdb_id, pe.id
            from _tmdb_people tp
            join _tmdb_credits c on c.person_tmdb_id = tp.tmdb_id
            join productions pr on pr.type = c.production_type
                               and pr.tmdb_id = c.production_tmdb_id
            join production_people pp on pp.production_id = pr.id
            join people pe on pe.id = pp.person_id
            where lower(pe.name) = lower(tp.name) and pe.tmdb_id is null
              and not exists (select 1 from people o where o.tmdb_id = tp.tmdb_id)
            order by tp.tmdb_id, pe.id
        ) m
        where people.id = m.id
        returning false""",
    "people_tmdb": """
        insert into people (name, tmdb_id, source, source_url)
        select name, tmdb_id, 'tmdb', 'https://www.themoviedb.org/person/' || tmdb_id
        from _tmdb_people
        on conflict (tmdb_id) do update set name = excluded.name
        where people.source = 'tmdb' and people.name is distinct from excluded.name
        returning xmax = 0""",
    "production_people": """
        insert into production_people (production_id, person_id, role)
        select pr.id, pe.id, c.role
        from _credits c
        join productions pr on pr.wikidata_qid = c.production_qid
        join people pe on pe.wikidata_qid = c.person_qid
        on conflict do nothing
        returning true""",
    "production_people_tmdb": """
        insert into production_people (production_id, person_id, role)
        select pr.id, pe.id, c.role
        from _tmdb_credits c
        join productions pr on pr.type = c.production_type and pr.tmdb_id = c.production_tmdb_id
        join people pe on pe.tmdb_id = c.person_tmdb_id
        on conflict do nothing
        returning true""",
    "shots": """
        insert into shots (production_id, place_id, scene_note, confidence, status,
                           source, source_url)
        select pr.id, p.id, s.scene_note, s.confidence, s.status, s.source, s.source_url
        from _shots s
        join productions pr on pr.wikidata_qid = s.production_qid
        join places p on p.wikidata_qid = s.place_qid
        on conflict (production_id, place_id, episode, timestamp_s) do nothing
        returning true""",
    "photos": """
        insert into photos (place_id, url, author, licence, licence_url, commons_id,
                            source, source_url)
        select p.id, ph.url, ph.author, ph.licence, ph.licence_url, ph.commons_id,
               'commons', ph.source_url
        from _photos ph
        join places p on p.wikidata_qid = ph.place_qid
        on conflict (commons_id) do update set
            url = excluded.url, author = excluded.author, licence = excluded.licence,
            licence_url = excluded.licence_url
        where (photos.url, photos.author, photos.licence, photos.licence_url)
              is distinct from
              (excluded.url, excluded.author, excluded.licence, excluded.licence_url)
        returning xmax = 0""",
}


# The photo a spot's page opens with (api/covers.json); a photo keeps its place.
UPSERTS["covers"] = """
    update photos set cover = commons_id = any(%(covers)s)
    where cover is distinct from (commons_id = any(%(covers)s)) and commons_id is not null
    returning false"""

# Article mentions of unknown places join the review queue once (0011).
UPSERTS["review_queue"] = """
    insert into submissions (production_text, place_text, city, link, note, origin, status)
    select production_text, place_text, city, link, note, 'article', 'pending'
    from _queued
    on conflict (lower(production_text), lower(place_text), lower(coalesce(city, '')))
        where origin = 'article'
        do nothing
    returning true"""

# The order matters: TMDB people can only be matched to ours once our own
# credits are in (people_tmdb_linked reads production_people).
UPSERTS = {
    k: UPSERTS[k]
    for k in (
        "places",
        "productions",
        "releases",
        "people",
        "production_people",
        "people_tmdb_linked",
        "people_tmdb",
        "production_people_tmdb",
        "shots",
        "photos",
        "covers",
        "review_queue",
    )
}


PRODUCTION_COLUMNS = [
    "title",
    "type",
    "year",
    "wikidata_qid",
    "tmdb_id",
    "imdb_id",
    "poster_url",
    "youtube_id",
    "source",
    "source_url",
    "aliases",
]


def _production_row(p: Production) -> tuple:
    return (
        p.title,
        p.type,
        p.year,
        p.wikidata_qid,
        p.tmdb_id,
        p.imdb_id,
        p.poster_url,
        p.youtube_id,
        p.source,
        p.source_url,
        p.aliases,
    )


PREPARE = """
update _productions s set tmdb_id = null
where s.tmdb_id is not null and exists (
    select 1 from productions o
    where o.type = s.type and o.tmdb_id = s.tmdb_id
      and o.wikidata_qid is distinct from s.wikidata_qid);
delete from _releases r
where exists (select 1 from _productions s where s.type = r.type and s.tmdb_id = r.tmdb_id);
"""


def _copy(cur, table: str, columns: Sequence[str], rows) -> None:
    with cur.copy(f"copy {table} ({', '.join(columns)}) from stdin") as cp:
        for row in rows:
            cp.write_row(row)


def load(conn, c: Catalog) -> dict[str, dict[str, int]]:
    """Upsert the catalogue. The caller owns the transaction."""
    by_key = {p.key: p.wikidata_qid for p in c.places}
    with conn.cursor() as cur:
        # PostGIS lives in `extensions` on Supabase and in `public` elsewhere.
        cur.execute("set local search_path = public, extensions, pg_temp")
        cur.execute(STAGING)
        _copy(
            cur,
            "_places",
            [
                "name",
                "wikidata_qid",
                "city",
                "country",
                "lat",
                "lon",
                '"precision"',
                "commons_category",
                "popularity",
                "source",
                "source_url",
                "aliases",
            ],
            (
                (
                    p.name,
                    p.wikidata_qid,
                    p.city,
                    p.country,
                    p.lat,
                    p.lon,
                    p.precision,
                    p.commons_category,
                    p.popularity,
                    p.source,
                    p.source_url,
                    p.aliases,
                )
                for p in c.places
            ),
        )
        _copy(
            cur,
            "_productions",
            PRODUCTION_COLUMNS,
            (_production_row(p) for p in c.productions),
        )
        _copy(cur, "_releases", PRODUCTION_COLUMNS, (_production_row(p) for p in c.releases))
        _copy(
            cur,
            "_queued",
            ["production_text", "place_text", "city", "link", "note"],
            (
                (q["production_text"], q["place_text"], q["city"], q["link"], q["note"])
                for q in c.queued
            ),
        )
        _copy(
            cur,
            "_tmdb_people",
            ["tmdb_id", "name"],
            ((p.tmdb_id, p.name) for p in c.tmdb_people),
        )
        _copy(
            cur,
            "_tmdb_credits",
            ["production_type", "production_tmdb_id", "person_tmdb_id", "role"],
            (
                (x.production_type, x.production_tmdb_id, x.person_tmdb_id, x.role)
                for x in c.tmdb_credits
            ),
        )
        # A TMDB id already used by another title in the database (say, a
        # release that Wikidata later added) stays with that title.
        cur.execute(PREPARE)
        _copy(
            cur,
            "_people",
            ["name", "wikidata_qid", "tmdb_id", "source"],
            ((p.name, p.wikidata_qid, p.tmdb_id, p.source) for p in c.people),
        )
        _copy(
            cur,
            "_credits",
            ["production_qid", "person_qid", "role"],
            ((x.production_qid, x.person_qid, x.role) for x in c.credits),
        )
        _copy(
            cur,
            "_shots",
            [
                "production_qid",
                "place_qid",
                "scene_note",
                "confidence",
                "status",
                "source",
                "source_url",
            ],
            (
                (
                    s.production_qid,
                    by_key[s.place_key],
                    s.scene_note,
                    s.confidence,
                    s.status,
                    s.source,
                    s.source_url,
                )
                for s in c.shots
            ),
        )
        _copy(
            cur,
            "_photos",
            ["place_qid", "url", "author", "licence", "licence_url", "commons_id", "source_url"],
            (
                (
                    by_key[ph.place_key],
                    ph.url,
                    clean_author(ph.author) or "Unknown author",
                    ph.licence,
                    ph.licence_url,
                    ph.commons_id,
                    f"https://commons.wikimedia.org/wiki/File:{ph.file_name.replace(' ', '_')}",
                )
                for ph in c.photos
            ),
        )
        counts = {}
        covers = [x["commons_id"] for x in json.loads(COVERS.read_text()).values()]
        for table, sql in UPSERTS.items():
            args = {"covers": covers} if table == "covers" else None
            flags = [r[0] for r in cur.execute(sql, args).fetchall()]
            counts[table] = {"added": sum(flags), "updated": len(flags) - sum(flags)}
    return counts


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dry-run", action="store_true", help="check the files, touch nothing")
    args = parser.parse_args(argv)

    c = read_catalog()
    print(
        f"Catalogue: {len(c.places)} places, {len(c.productions)} productions, "
        f"{len(c.people)} people, {len(c.credits)} credits, {len(c.shots)} shots, "
        f"{len(c.photos)} photos; from TMDB: "
        f"{sum(p.poster_url is not None for p in c.productions)} posters, "
        f"{len(c.releases)} new releases, "
        f"{len(c.tmdb_people)} people, {len(c.tmdb_credits)} credits"
    )
    for what, n in sorted(c.dropped.items()):
        print(f"  skipped {n:>5}  {what}")
    if args.dry_run:
        return 0
    if not c.places:
        print("Nothing to load: run the data pipeline first (make data).")
        return 1

    import psycopg
    from dotenv import dotenv_values

    url = os.environ.get("SUPABASE_DB_URL") or dotenv_values(ROOT / ".env").get("SUPABASE_DB_URL")
    if not url:
        print("Set SUPABASE_DB_URL in .env first (Supabase -> Connect -> Session pooler).")
        return 1
    try:
        with psycopg.connect(url, connect_timeout=15) as conn, conn.transaction():
            counts = load(conn, c)
    except psycopg.Error as err:
        print(f"Load failed: {type(err).__name__}. Nothing was changed.")
        return 1
    for table, n in counts.items():
        print(f"  {table:<18} {n['added']:>6} added  {n['updated']:>6} updated")
    print("Supabase is up to date.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
