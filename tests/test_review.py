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
    place = review.create_place(db, "Secret Cove", "Mumbai", 19.10, 72.80)
    review.accept(db, sub_id(db, "Secret Cove"), kantaar, place)
    row = db.execute(
        "select p.country, p.precision, p.source, s.source from shots s "
        "join places p on p.id = s.place_id where p.name = 'Secret Cove'"
    ).fetchone()
    assert row == ("India", "spot", "review", "wikipedia+groq")
    with pytest.raises(ValueError):
        review.create_place(db, "Bad", "Mumbai", 123.0, 73.0)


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
        "city": "Mumbai",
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
        "Mumbai",
        "https://en.wikipedia.org/wiki/Cliff_Booth",
    )
    assert "storefronts" in row[4] and "around the Highland Theatre" in row[4]


FRAME_SEED = """
update places set wikidata_qid = 'Q999' where name = 'Chapora Fort';
insert into frame_links (upload_id, place_key, model_version, confidence, title_text, embedding)
values ('00000000-0000-4000-8000-000000000001', 'Q999', 'v1', 0.93, 'Dil Chahta Hai',
        array[0.1, 0.2, 0.3]::real[]),
       ('00000000-0000-4000-8000-000000000002', 'Q999', 'v1', 0.88, 'Not a film', array[0.5]);
"""


@needs_db
def test_frame_proposals_wait_in_the_queue_until_a_person_accepts_one(db):
    db.execute(FRAME_SEED)
    frames = [i for i in review.pending(db) if i.kind == "frame"]
    assert [(f.title, f.place) for f in frames] == [
        ("Dil Chahta Hai", "Chapora Fort"),
        ("Not a film", "Chapora Fort"),
    ]
    assert "93% sure" in frames[0].origin
    # Nothing is live before review.
    live = "select count(*) from shots where source = 'frame-match' and status = 'live'"
    assert db.execute(live).fetchone()[0] == 0
    film = db.execute("select id from productions where title = 'Dil Chahta Hai'").fetchone()[0]
    shot = review.accept_frame(db, frames[0].id, film)
    assert db.execute(live).fetchone()[0] == 1
    row = db.execute("select status, shot_id from frame_links where id = %s", (frames[0].id,))
    assert row.fetchone() == ("accepted", shot)
    review.reject_frame(db, frames[1].id, "not a film")
    status, emb = db.execute(
        "select status, embedding from frame_links where id = %s", (frames[1].id,)
    ).fetchone()
    assert status == "rejected" and emb is None
    with pytest.raises(ValueError):
        review.accept_frame(db, frames[1].id, film)  # decided already


@needs_db
def test_website_visitors_cannot_read_or_write_frame_proposals(db):
    import psycopg

    db.execute(FRAME_SEED)
    db.execute("set local role anon")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.execute("select * from frame_links")


@pytest.fixture
def ours(tmp_path):
    """Our files: a film with a poster and a cast, but no spot, so not on the website."""
    from data_pipeline.load import read_catalog

    def put(path, *rows):
        path.parent.mkdir(exist_ok=True)
        path.write_text("".join(json.dumps(r) + "\n" for r in rows))

    wd = tmp_path / "wikidata"
    film = {"type": "film", "source": "wikidata"}
    put(tmp_path / "places_merged.jsonl")
    put(wd / "productions.jsonl",
        {**film, "title": "Munna Bhai M.B.B.S.", "year": 2003, "wikidata_qid": "Q262778"},
        {**film, "title": "Other Film", "year": 2004, "wikidata_qid": "Q7"})  # fmt: skip
    put(wd / "people.jsonl",
        {"name": "Sanjay Dutt", "wikidata_qid": "Q11", "source": "wikidata"},
        {"name": "Someone Else", "wikidata_qid": "Q12", "source": "wikidata"})  # fmt: skip
    put(wd / "credits.jsonl",
        {"production_qid": "Q262778", "person_qid": "Q11", "role": "actor"},
        {"production_qid": "Q7", "person_qid": "Q12", "role": "actor"})  # fmt: skip
    return tmp_path, read_catalog(tmp_path)


NAMES = {"names": ["Munna Bhai M.B.B.S.", "Munnabhai MBBS"], "article": "Munna Bhai M.B.B.S."}


def test_one_title_comes_with_its_cast_and_nothing_else(ours):
    from data_pipeline.load import one_title

    folder, catalog = ours
    assert catalog.productions == []  # no spot: not for the website
    assert len(catalog.every_title) == 2
    c = one_title("Q262778", folder)
    assert [p.title for p in c.productions] == ["Munna Bhai M.B.B.S."]
    assert [p.name for p in c.people] == ["Sanjay Dutt"]
    assert (c.shots, c.places, len(c.credits)) == ([], [], 1)


def add_from(folder):
    return lambda conn, qid: review.add_title(conn, qid, folder, names=lambda _: NAMES)


MUNNA = """insert into submissions (production_text, place_text, city, origin) values
  ('Munna Bhai MBBS', 'Grant Medical College', 'Mumbai', 'article') returning id"""


@needs_db
def test_accepting_a_film_the_website_doesnt_have_adds_it(db, ours):
    folder, catalog = ours
    sub = db.execute(MUNNA).fetchone()[0]
    said: list[str] = []
    counts = review.walk(db, ask=lambda _: "1 new 18.96 72.83", say=said.append,
                         known=catalog.every_title, only=sub, add=add_from(folder))  # fmt: skip
    assert counts == {"accepted": 1, "rejected": 0, "skipped": 0}
    assert any("not on the website yet" in line for line in said)
    db.execute("set local role anon")
    for query in ("p_production => 'munnabhai mbbs'", "p_person => 'Sanjay Dutt'"):
        seen = db.execute(f"select title, place_name from ask_search({query})").fetchall()
        assert seen == [("Munna Bhai M.B.B.S.", "Grant Medical College")]


@needs_db
@pytest.mark.parametrize("answer", ["1 new 123 72.83", "0 new 18.96 72.83", "9 new 18.96 72.83"])
def test_a_wrong_answer_adds_no_film(db, ours, answer):
    folder, catalog = ours
    sub = db.execute(MUNNA).fetchone()[0]
    counts = review.walk(db, ask=lambda _: answer, say=lambda _: None,
                         known=catalog.every_title, only=sub, add=add_from(folder))  # fmt: skip
    assert counts["skipped"] == 1
    found = db.execute("select count(*) from productions where wikidata_qid = 'Q262778'")
    assert found.fetchone()[0] == 0


@needs_db
def test_a_film_the_website_has_under_another_name_is_offered_once(db, ours):
    _, catalog = ours
    db.execute("insert into productions (title, type, wikidata_qid, source) "
               "values ('Doctor Munna', 'film', 'Q262778', 'test')")  # fmt: skip
    sub = db.execute(MUNNA).fetchone()[0]
    item = next(i for i in review.pending(db) if i.id == sub)
    titles, _ = review.offered(db, item, catalog.every_title)
    assert [(t.title, t.id is not None) for t in titles] == [("Doctor Munna", True)]


@needs_db
def test_wikipedias_brackets_dont_hide_a_film(db, ours):
    """'King (2026 film)' in an article is 'King' on the website."""
    _, catalog = ours
    db.execute(
        "insert into productions (title, year, type, source) values "
        "('Test King', 2002, 'film', 'test'), ('Test King', 2026, 'film', 'test')"
    )
    sub = db.execute(
        "insert into submissions (production_text, place_text, city, origin) values "
        "('Test King (2002 film)', 'Ellora Studios', 'Mumbai', 'article') returning id"
    ).fetchone()[0]
    item = next(i for i in review.pending(db) if i.id == sub)
    titles, _ = review.offered(db, item, catalog.every_title)
    assert [(t.title, t.year) for t in titles] == [("Test King", 2002), ("Test King", 2026)]
