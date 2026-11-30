"""Load the catalogue into Supabase: places, productions, people, shots, photos.

The website's Near Me, Explore, trails and feed read from these tables
(docs/database.md), so this is what makes them show something.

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
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from data_pipeline.config import PROCESSED_DIR, ROOT
from data_pipeline.io import read_jsonl
from data_pipeline.models import Credit, Person, Photo, Place, Production, Shot

WIKIDATA_DIR = PROCESSED_DIR / "wikidata"


@dataclass
class Catalog:
    places: list[Place] = field(default_factory=list)
    productions: list[Production] = field(default_factory=list)
    people: list[Person] = field(default_factory=list)
    credits: list[Credit] = field(default_factory=list)
    shots: list[Shot] = field(default_factory=list)
    photos: list[Photo] = field(default_factory=list)
    dropped: dict[str, int] = field(default_factory=dict)

    def drop(self, what: str, n: int = 1) -> None:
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


def read_catalog(processed: Path = PROCESSED_DIR) -> Catalog:
    """Read and cross-check the pipeline's files. Pure: no database."""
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
    c.productions = list(prods.values())

    for s in _read(wd / "shots.jsonl", Shot, c, "shots"):
        if s.place_key in place_keys and s.production_qid in prods:
            c.shots.append(s)
        else:
            c.drop("shots: unknown place or production")

    people = {
        p.wikidata_qid: p for p in _read(wd / "people.jsonl", Person, c, "people") if p.wikidata_qid
    }
    used: set[str] = set()
    for cr in _read(wd / "credits.jsonl", Credit, c, "credits"):
        if cr.production_qid in prods and cr.person_qid in people:
            c.credits.append(cr)
            used.add(cr.person_qid)
        else:
            c.drop("credits: unknown production or person")
    # Only people credited on a loaded production; nobody else is stored.
    c.people = [people[q] for q in sorted(used)]

    commons: set[int] = set()
    for ph in _read(processed / "photos.jsonl", Photo, c, "photos"):
        if ph.place_key not in place_keys:
            c.drop("photos: unknown place")
        elif ph.commons_id in commons:
            c.drop("photos: same Commons file at a second place")
        else:
            commons.add(ph.commons_id)
            c.photos.append(ph)
    return c


# ---- Database ---------------------------------------------------------------

STAGING = """
create temp table if not exists _places (
    name text, wikidata_qid text, city text, country text, lat float8, lon float8,
    "precision" text, commons_category text, popularity int, source text, source_url text);
create temp table if not exists _productions (
    title text, type text, year int, wikidata_qid text, tmdb_id int, imdb_id text,
    source text, source_url text);
create temp table if not exists _people (name text, wikidata_qid text, tmdb_id int, source text);
create temp table if not exists _credits (production_qid text, person_qid text, role text);
create temp table if not exists _shots (
    production_qid text, place_qid text, scene_note text, confidence real,
    source text, source_url text);
create temp table if not exists _photos (
    place_qid text, url text, author text, licence text, licence_url text,
    commons_id bigint, source_url text);
truncate _places, _productions, _people, _credits, _shots, _photos;
"""

# Each statement returns one row per touched record: true = inserted, false = updated.
UPSERTS = {
    "places": """
        insert into places (name, wikidata_qid, city, country, geom, "precision",
                            commons_category, popularity, source, source_url)
        select name, wikidata_qid, city, country,
               st_setsrid(st_makepoint(lon, lat), 4326)::geography, "precision",
               commons_category, popularity, source, source_url
        from _places
        on conflict (wikidata_qid) do update set
            name = excluded.name, city = excluded.city, country = excluded.country,
            geom = excluded.geom, "precision" = excluded."precision",
            commons_category = excluded.commons_category, popularity = excluded.popularity,
            source_url = excluded.source_url
        where (places.name, places.city, places.country, places.geom::text, places."precision",
               places.commons_category, places.popularity, places.source_url)
              is distinct from
              (excluded.name, excluded.city, excluded.country, excluded.geom::text,
               excluded."precision", excluded.commons_category, excluded.popularity,
               excluded.source_url)
        returning xmax = 0""",
    "productions": """
        insert into productions (title, type, year, wikidata_qid, tmdb_id, imdb_id,
                                 source, source_url)
        select title, type, year, wikidata_qid, tmdb_id, imdb_id, source, source_url
        from _productions
        on conflict (wikidata_qid) do update set
            title = excluded.title, type = excluded.type, year = excluded.year,
            imdb_id = coalesce(excluded.imdb_id, productions.imdb_id),
            tmdb_id = coalesce(productions.tmdb_id, excluded.tmdb_id),
            source_url = excluded.source_url
        where (productions.title, productions.type, productions.year, productions.source_url,
               productions.imdb_id)
              is distinct from
              (excluded.title, excluded.type, excluded.year, excluded.source_url,
               coalesce(excluded.imdb_id, productions.imdb_id))
        returning xmax = 0""",
    "people": """
        insert into people (name, wikidata_qid, tmdb_id, source, source_url)
        select name, wikidata_qid, tmdb_id, source,
               'https://www.wikidata.org/wiki/' || wikidata_qid
        from _people
        on conflict (wikidata_qid) do update set name = excluded.name
        where people.name is distinct from excluded.name
        returning xmax = 0""",
    "production_people": """
        insert into production_people (production_id, person_id, role)
        select pr.id, pe.id, c.role
        from _credits c
        join productions pr on pr.wikidata_qid = c.production_qid
        join people pe on pe.wikidata_qid = c.person_qid
        on conflict do nothing
        returning true""",
    "shots": """
        insert into shots (production_id, place_id, scene_note, confidence, status,
                           source, source_url)
        select pr.id, p.id, s.scene_note, s.confidence, 'live', s.source, s.source_url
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
                )
                for p in c.places
            ),
        )
        _copy(
            cur,
            "_productions",
            [
                "title",
                "type",
                "year",
                "wikidata_qid",
                "tmdb_id",
                "imdb_id",
                "source",
                "source_url",
            ],
            (
                (
                    p.title,
                    p.type,
                    p.year,
                    p.wikidata_qid,
                    p.tmdb_id,
                    p.imdb_id,
                    p.source,
                    p.source_url,
                )
                for p in c.productions
            ),
        )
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
            ["production_qid", "place_qid", "scene_note", "confidence", "source", "source_url"],
            (
                (
                    s.production_qid,
                    by_key[s.place_key],
                    s.scene_note,
                    s.confidence,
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
                    ph.author,
                    ph.licence,
                    ph.licence_url,
                    ph.commons_id,
                    f"https://commons.wikimedia.org/wiki/File:{ph.file_name.replace(' ', '_')}",
                )
                for ph in c.photos
            ),
        )
        counts = {}
        for table, sql in UPSERTS.items():
            flags = [r[0] for r in cur.execute(sql).fetchall()]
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
        f"{len(c.photos)} photos"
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
