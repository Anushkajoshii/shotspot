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


def test_cast_fetched_later_for_article_titles_is_loaded_once(processed):
    write(
        processed / "credits" / "people.jsonl",
        [{"name": "Director Two", "wikidata_qid": "Q502", "source": "wikidata"}],
    )
    write(
        processed / "credits" / "credits.jsonl",
        [
            {"production_qid": "Q200", "person_qid": "Q502", "role": "director"},
            {"production_qid": "Q100", "person_qid": "Q500", "role": "actor"},  # already known
        ],
    )
    c = read_catalog(processed)
    assert sorted((x.production_qid, x.person_qid) for x in c.credits) == [
        ("Q100", "Q500"), ("Q200", "Q502")
    ]  # fmt: skip
    assert sorted(p.name for p in c.people) == ["Director Two", "Star One"]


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
    added = {t: n["added"] for t, n in counts.items()}
    assert {
        t: added[t]
        for t in ("places", "productions", "people", "production_people", "shots", "photos")
    } == {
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


@needs_db
def test_other_names_are_loaded_and_never_wiped_by_a_run_without_them(db, processed):
    file = processed / "aliases" / "aliases.jsonl"
    write(file, [{"wikidata_qid": "Q100", "names": ["Film A", "FA"], "article": "Film A"}])
    load(db, read_catalog(processed))
    names = "select aliases from productions where wikidata_qid = 'Q100'"
    assert db.execute(names).fetchone()[0] == ["FA"]
    assert load(db, read_catalog(processed))["productions"] == {"added": 0, "updated": 0}
    file.unlink()
    assert load(db, read_catalog(processed))["productions"] == {"added": 0, "updated": 0}
    assert db.execute(names).fetchone()[0] == ["FA"]


# ---- TMDB (posters, releases, cast) -------------------------------------------


@pytest.fixture
def with_tmdb(processed: Path) -> Path:
    t = processed / "tmdb"
    write(
        t / "matches.jsonl",
        [
            {
                "production_qid": "Q100",
                "tmdb_id": 10,
                "poster_url": "https://image.tmdb.org/t/p/w342/a.jpg",
            },
            {"production_qid": "Q200", "tmdb_id": 10},  # series: different kind, so allowed
            {"production_qid": "Q999", "tmdb_id": 11},  # unknown title
        ],
    )
    write(
        t / "releases.jsonl",
        [
            {"title": "Brand New", "type": "film", "year": 2026, "tmdb_id": 50, "source": "tmdb",
             "poster_url": "https://image.tmdb.org/t/p/w342/n.jpg"},
            {"title": "Film A again", "type": "film", "tmdb_id": 10, "source": "tmdb"},  # taken
        ],
    )  # fmt: skip
    write(
        t / "people.jsonl",
        [
            {"tmdb_id": 900, "name": "star one"},  # same person as Wikidata's "Star One"
            {"tmdb_id": 901, "name": "New Face"},
            {"tmdb_id": 902, "name": "Never Credited"},
        ],
    )
    write(
        t / "credits.jsonl",
        [
            {
                "production_type": "film",
                "production_tmdb_id": 10,
                "person_tmdb_id": 900,
                "role": "actor",
            },
            {
                "production_type": "film",
                "production_tmdb_id": 10,
                "person_tmdb_id": 901,
                "role": "director",
            },
            {
                "production_type": "film",
                "production_tmdb_id": 50,
                "person_tmdb_id": 901,
                "role": "actor",
            },
            {
                "production_type": "film",
                "production_tmdb_id": 77,
                "person_tmdb_id": 901,
                "role": "actor",
            },
        ],
    )
    return processed


def test_read_catalog_adds_posters_releases_and_tmdb_cast(with_tmdb):
    c = read_catalog(with_tmdb)
    by_qid = {p.wikidata_qid: p for p in c.productions}
    assert (by_qid["Q100"].tmdb_id, by_qid["Q100"].poster_url) == (
        10,
        "https://image.tmdb.org/t/p/w342/a.jpg",
    )
    assert by_qid["Q200"].tmdb_id == 10
    # Mumbai only (ADR-024): a new release with no filming spot isn't loaded,
    # and neither is its cast's credit on it.
    assert c.releases == [] and c.dropped["tmdb releases: no spot in our cities"] == 1
    assert [p.tmdb_id for p in c.tmdb_people] == [900, 901]  # 902 credited nowhere
    assert len(c.tmdb_credits) == 2
    assert c.dropped["tmdb: match for an unknown title"] == 1
    assert c.dropped["tmdb: release already matched"] == 1
    assert c.dropped["tmdb credits: unknown title or person"] == 1


@needs_db
def test_load_links_tmdb_people_only_on_the_same_title(db, with_tmdb):
    counts = load(db, read_catalog(with_tmdb))
    assert counts["releases"] == {"added": 0, "updated": 0}  # no spot, not loaded
    assert counts["people_tmdb_linked"] == {"added": 0, "updated": 1}
    poster = db.execute(
        "select poster_url from productions where wikidata_qid = 'Q100'"
    ).fetchone()[0]
    assert poster.endswith("/a.jpg")
    # "Star One" (Wikidata) and "star one" (TMDB) are credited on Film A: one person.
    assert db.execute("select tmdb_id from people where name = 'Star One'").fetchone()[0] == 900
    assert db.execute("select count(*) from people where tmdb_id = 900").fetchone()[0] == 1
    # The new face is added, with credits on Film A and on the new release.
    roles = db.execute(
        "select pr.title, pp.role from production_people pp "
        "join people pe on pe.id = pp.person_id join productions pr on pr.id = pp.production_id "
        "where pe.tmdb_id = 901 order by 1"
    ).fetchall()
    assert roles == [("Film A", "director")]
    again = load(db, read_catalog(with_tmdb))
    assert all(n == {"added": 0, "updated": 0} for n in again.values())


@needs_db
def test_same_name_on_a_different_title_is_not_merged(db, with_tmdb):
    # Make the TMDB "star one" credited only on the new release, not on Film A.
    # The release has no Mumbai spot, so that credit isn't loaded at all.
    rows = [json.loads(x) for x in (with_tmdb / "tmdb" / "credits.jsonl").read_text().splitlines()]
    rows[0]["production_tmdb_id"] = 50
    write(with_tmdb / "tmdb" / "credits.jsonl", rows)
    load(db, read_catalog(with_tmdb))
    names = db.execute(
        "select name, tmdb_id from people where lower(name) = 'star one' order by 2"
    ).fetchall()
    assert names == [("Star One", None)]  # never merged with TMDB's "star one"


# ---- Spots found in articles (data_pipeline/extract.py) ------------------------------------


@pytest.fixture
def with_articles(processed: Path) -> Path:
    # Wikidata already knows Film A at Q1 and Q2, and Series B at Q1.
    url = "https://en.wikipedia.org/wiki/Series_B"
    write(
        processed / "extract" / "shots.jsonl",
        [
            {"production_qid": "Q200", "place_key": "Q2", "confidence": 0.6,
             "status": "pending_review", "scene_note": "rooftop chase",
             "source": "wikipedia+groq", "source_url": url},
            {"production_qid": "Q200", "place_key": "Q2", "confidence": 0.95, "status": "live",
             "source": "wikipedia+groq"},  # same pair again
            {"production_qid": "Q100", "place_key": "Q2", "confidence": 0.9, "status": "live",
             "source": "wikipedia+groq"},  # Wikidata already has it
            {"production_qid": "Q404", "place_key": "Q2", "confidence": 0.9, "status": "live",
             "source": "wikipedia+groq"},  # unknown title
        ],
    )  # fmt: skip
    return processed


def test_read_catalog_adds_article_spots_without_duplicates(with_articles):
    c = read_catalog(with_articles)
    article = [s for s in c.shots if s.source == "wikipedia+groq"]
    assert [(s.production_qid, s.place_key, s.status) for s in article] == [
        ("Q200", "Q2", "pending_review")
    ]
    assert c.dropped["article shots: already known"] == 2
    assert c.dropped["article shots: unknown place or title"] == 1


@needs_db
def test_pending_article_spots_stay_hidden_from_visitors(db, with_articles):
    load(db, read_catalog(with_articles))
    row = db.execute(
        "select s.status, s.scene_note from shots s join productions pr on pr.id = s.production_id "
        "join places p on p.id = s.place_id where pr.title = 'Series B' and p.wikidata_qid = 'Q2'"
    ).fetchone()
    assert row == ("pending_review", "rooftop chase")
    db.execute("set local role anon")
    near_q2 = [
        r[0] for r in db.execute("select title from nearby(18.9440, 72.8230, 100)").fetchall()
    ]
    assert near_q2 == ["Film A"]  # Series B's spot there waits for review
    assert (
        db.execute("select count(*) from shots where status = 'pending_review'").fetchone()[0] == 0
    )
