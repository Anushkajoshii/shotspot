"""The review queue tool (data_pipeline/review.py), against a real PostGIS."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from data_pipeline import review

URL = os.environ.get("SHOTSPOT_TEST_DB_URL")
needs_db = pytest.mark.skipif(not URL, reason="set SHOTSPOT_TEST_DB_URL to run")

SEED = """
insert into places (name, city, country, geom, popularity, source) values
  ('Palolem Beach', 'Goa', 'India', 'SRID=4326;POINT(74.0233 15.0100)', 20, 'test'),
  ('Chapora Fort', 'Goa', 'India', 'SRID=4326;POINT(73.7397 15.6058)', 30, 'test');
insert into productions (title, type, year, source) values
  ('Dil Chahta Hai', 'film', 2001, 'test'), ('Kantaar', 'film', 2024, 'test');
insert into submissions (production_text, place_text, city, link, origin) values
  ('Dil Chahta Hai', 'Chapora Fort', 'Goa', 'https://example.org/dch', 'visitor'),
  ('Kantaar', 'Secret Cove', 'Goa', 'https://en.wikipedia.org/wiki/Kantaar', 'article'),
  ('Spam', 'Nowhere', null, null, 'visitor');
insert into shots (production_id, place_id, status, confidence, source)
select pr.id, p.id, 'pending_review', 0.6, 'wikipedia+groq'
from productions pr, places p where pr.title = 'Kantaar' and p.name = 'Palolem Beach';
"""


@pytest.fixture
def db():
    import psycopg

    with psycopg.connect(URL) as conn, conn.transaction(force_rollback=True):
        conn.execute(SEED)
        yield conn


def sub_id(db, place):
    return db.execute("select id from submissions where place_text = %s", (place,)).fetchone()[0]


def test_safe_removes_control_and_direction_characters():
    tricky = "Fine\x1b[2J" + chr(0x202E) + "txt.exe" + chr(0x2066) + "\nnext\tline"
    assert review.safe(tricky) == "Fine[2Jtxt.exe next line"
    assert review.safe("x" * 50, max_len=10) == "xxxxxxxxx…"


def test_like_escapes_wildcards():
    assert review.like("50%_off") == "%50\\%\\_off%"


@needs_db
def test_the_queue_lists_suggestions_and_pending_spots(db):
    items = review.pending(db)
    assert [(i.kind, i.place) for i in items] == [
        ("submission", "Chapora Fort"),
        ("submission", "Secret Cove"),
        ("submission", "Nowhere"),
        ("shot", "Palolem Beach"),
    ]
    titles, places = review.candidates(db, items[0])
    assert titles[0][1] == "Dil Chahta Hai" and places[0][1] == "Chapora Fort"


@needs_db
def test_accepting_puts_the_spot_live_for_visitors(db):
    titles, places = review.candidates(db, review.pending(db)[0])
    review.accept(db, sub_id(db, "Chapora Fort"), titles[0][0], places[0][0], note="checked")
    status, note = db.execute(
        "select status, review_note from submissions where place_text = 'Chapora Fort'"
    ).fetchone()
    assert (status, note) == ("accepted", "checked")
    db.execute("set local role anon")
    seen = db.execute("select title, place_name from ask_search(p_place => 'Chapora')").fetchall()
    assert seen == [("Dil Chahta Hai", "Chapora Fort")]
    db.execute("set local role postgres")
    source = db.execute(
        "select s.source, s.source_url from shots s join places p on p.id = s.place_id "
        "where p.name = 'Chapora Fort'"
    ).fetchone()
    assert source == ("community", "https://example.org/dch")


@needs_db
def test_accepting_with_a_new_place(db):
    kantaar = db.execute("select id from productions where title = 'Kantaar'").fetchone()[0]
    place = review.create_place(db, "Secret Cove", "Goa", 15.40, 73.90)
    review.accept(db, sub_id(db, "Secret Cove"), kantaar, place)
    row = db.execute(
        "select p.country, p.precision, p.source, s.source from shots s "
        "join places p on p.id = s.place_id where p.name = 'Secret Cove'"
    ).fetchone()
    assert row == ("India", "spot", "review", "wikipedia+groq")
    with pytest.raises(ValueError):
        review.create_place(db, "Bad", "Goa", 123.0, 73.0)


@needs_db
def test_rejecting_and_pending_shots(db):
    review.reject(db, sub_id(db, "Nowhere"), note="spam")
    assert (
        db.execute("select status from submissions where place_text = 'Nowhere'").fetchone()[0]
        == "rejected"
    )
    with pytest.raises(ValueError):
        review.reject(db, sub_id(db, "Nowhere"))  # already decided
    shot = db.execute("select id from shots where status = 'pending_review'").fetchone()[0]
    review.set_shot(db, shot, "live")
    assert db.execute("select status from shots where id = %s", (shot,)).fetchone()[0] == "live"


@needs_db
def test_walking_the_queue(db):
    answers = iter(["1 1", "r", "not real", "s", "a"])
    said: list[str] = []
    counts = review.walk(db, ask=lambda _: next(answers), say=said.append)
    assert counts == {"accepted": 2, "rejected": 1, "skipped": 1}
    assert (
        db.execute("select count(*) from submissions where status = 'pending'").fetchone()[0] == 1
    )
    assert any("Dil Chahta Hai" in line for line in said)


@needs_db
def test_article_mentions_join_the_queue_once(db, tmp_path: Path):
    from data_pipeline.load import load, read_catalog

    (tmp_path / "places_merged.jsonl").write_text("")
    wd = tmp_path / "wikidata"
    wd.mkdir()
    (wd / "productions.jsonl").write_text(
        json.dumps(
            {"title": "Cliff Booth", "type": "film", "wikidata_qid": "Q900", "source": "wikidata"}
        )
        + "\n"
    )
    ex = tmp_path / "extract"
    ex.mkdir()
    mention = {
        "production_qid": "Q900",
        "place_text": "Highland Theatre",
        "city": "Los Angeles",
        "scene": "storefronts",
        "quote": "around the Highland Theatre",
        "confidence": 0.9,
        "source_url": "https://en.wikipedia.org/wiki/Cliff_Booth",
    }
    (ex / "unmatched.jsonl").write_text(json.dumps(mention) + "\n")
    first = load(db, read_catalog(tmp_path))
    again = load(db, read_catalog(tmp_path))
    assert (first["review_queue"]["added"], again["review_queue"]["added"]) == (1, 0)
    row = db.execute(
        "select origin, status, city, link, note from submissions "
        "where place_text = 'Highland Theatre'"
    ).fetchone()
    assert row[:4] == (
        "article",
        "pending",
        "Los Angeles",
        "https://en.wikipedia.org/wiki/Cliff_Booth",
    )
    assert "storefronts" in row[4] and "around the Highland Theatre" in row[4]
