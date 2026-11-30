"""Loading the catalogue into Supabase (data_pipeline/load.py).

The file checks run everywhere. The database checks run only when
SHOTSPOT_TEST_DB_URL points at a throwaway PostGIS with the migrations
applied (CI's `migrations` job); each runs in a transaction that is rolled back.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from data_pipeline.load import load, read_catalog

URL = os.environ.get("SHOTSPOT_TEST_DB_URL")
needs_db = pytest.mark.skipif(not URL, reason="set SHOTSPOT_TEST_DB_URL to run")


def write(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def place(qid, name, lat, lon, **kw):
    return {
        "name": name,
        "wikidata_qid": qid,
        "city": "Mumbai",
        "country": "India",
        "lat": lat,
        "lon": lon,
        "precision": "spot",
        "popularity": 10,
        "source": "wikidata",
        **kw,
    }


def photo(place_key, commons_id):
    return {
        "place_key": place_key,
        "url": f"https://upload.wikimedia.org/x/{commons_id}.jpg",
        "file_name": f"Photo {commons_id}.jpg",
        "author": "Someone",
        "licence": "CC BY-SA 4.0",
        "commons_id": commons_id,
    }


@pytest.fixture
def processed(tmp_path: Path) -> Path:
    write(
        tmp_path / "places_merged.jsonl",
        [
            place("Q1", "Gateway of India", 18.9220, 72.8347),
            place("Q2", "Marine Drive", 18.9440, 72.8230),
            place("Q2", "Marine Drive (again)", 18.9440, 72.8230),  # duplicate
            place(None, "No ID Café", 19.0, 72.9),  # no Wikidata ID
            {"name": "Broken", "city": "Mumbai"},  # invalid record
        ],
    )
    wd = tmp_path / "wikidata"
    write(
        wd / "productions.jsonl",
        [
            {"title": "Film A", "type": "film", "year": 2019, "wikidata_qid": "Q100",
             "imdb_id": "tt1", "source": "wikidata"},
            {"title": "Series B", "type": "series", "year": 2023, "wikidata_qid": "Q200",
             "source": "wikidata"},
        ],
    )  # fmt: skip
    write(
        wd / "shots.jsonl",
        [
            {"production_qid": "Q100", "place_key": "Q1", "source": "wikidata"},
            {"production_qid": "Q100", "place_key": "Q2", "source": "wikidata"},
            {"production_qid": "Q200", "place_key": "Q1", "source": "wikidata"},
            {"production_qid": "Q100", "place_key": "Q999", "source": "wikidata"},  # no place
        ],
    )
    write(
        wd / "people.jsonl",
        [
            {"name": "Star One", "wikidata_qid": "Q500", "source": "wikidata"},
            {"name": "Never Credited", "wikidata_qid": "Q501", "source": "wikidata"},
        ],
    )
    write(
        wd / "credits.jsonl",
        [
            {"production_qid": "Q100", "person_qid": "Q500", "role": "actor"},
            {"production_qid": "Q100", "person_qid": "Q404", "role": "actor"},  # unknown
        ],
    )
    write(
        tmp_path / "photos.jsonl",
        [photo("Q1", 1), photo("Q2", 2), photo("Q2", 1), photo("Q999", 3)],
    )
    return tmp_path


def test_read_catalog_keeps_only_records_that_link_up(processed):
    c = read_catalog(processed)
    assert [p.name for p in c.places] == ["Gateway of India", "Marine Drive"]
    assert len(c.productions) == 2
    assert len(c.shots) == 3
    assert [p.name for p in c.people] == ["Star One"]  # uncredited people are not stored
    assert len(c.credits) == 1
    assert sorted(p.commons_id for p in c.photos) == [1, 2]
    assert c.dropped == {
        "places: invalid record": 1,
        "places: no Wikidata ID": 1,
        "places: duplicate": 1,
        "shots: unknown place or production": 1,
        "credits: unknown production or person": 1,
        "photos: same Commons file at a second place": 1,
        "photos: unknown place": 1,
    }


def test_read_catalog_with_no_files_is_empty(tmp_path):
    c = read_catalog(tmp_path)
    assert not c.places and not c.shots and not c.dropped


@pytest.fixture
def db():
    import psycopg

    with psycopg.connect(URL) as conn, conn.transaction(force_rollback=True):
        yield conn


@needs_db
def test_load_fills_every_table_and_links_them(db, processed):
    counts = load(db, read_catalog(processed))
    assert {t: n["added"] for t, n in counts.items()} == {
        "places": 2,
        "productions": 2,
        "people": 1,
        "production_people": 1,
        "shots": 3,
        "photos": 2,
    }
    rows = db.execute("select * from nearby(18.9220, 72.8347, 5000)").fetchall()
    assert len(rows) == 3  # three live shots within 5 km
    gateway = db.execute(
        "select st_y(geom::geometry), st_x(geom::geometry) from places where wikidata_qid = 'Q1'"
    ).fetchone()
    assert gateway == pytest.approx((18.9220, 72.8347))
    src = db.execute("select source_url from photos where commons_id = 1").fetchone()[0]
    assert src == "https://commons.wikimedia.org/wiki/File:Photo_1.jpg"


@needs_db
def test_loading_twice_changes_nothing(db, processed):
    load(db, read_catalog(processed))
    first_added = db.execute("select max(added_at) from places").fetchone()[0]
    again = load(db, read_catalog(processed))
    assert all(n == {"added": 0, "updated": 0} for n in again.values())
    assert db.execute("select count(*) from shots").fetchone()[0] == 3
    assert db.execute("select max(added_at) from places").fetchone()[0] == first_added


@needs_db
def test_changed_records_are_updated_not_duplicated(db, processed):
    load(db, read_catalog(processed))
    rows = [json.loads(x) for x in (processed / "places_merged.jsonl").read_text().splitlines()]
    rows[0]["popularity"] = 99
    write(processed / "places_merged.jsonl", rows)
    again = load(db, read_catalog(processed))
    assert again["places"] == {"added": 0, "updated": 1}
    assert db.execute("select popularity from places where wikidata_qid = 'Q1'").fetchone()[0] == 99
    assert db.execute("select count(*) from places").fetchone()[0] == 2
