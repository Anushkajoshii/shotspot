"""The website's database functions (db/migrations/0005), against a real PostGIS.

Runs only when SHOTSPOT_TEST_DB_URL points at a throwaway database with the
migrations applied (CI's `migrations` job does this). Each test seeds a few
places, productions and events inside a transaction that is rolled back, and
calls the functions as the `anon` role, exactly like a website visitor.

    SHOTSPOT_TEST_DB_URL=postgresql://postgres@127.0.0.1:55432/postgres \
        uv run pytest tests/test_db_functions.py
"""

from __future__ import annotations

import os

import pytest

URL = os.environ.get("SHOTSPOT_TEST_DB_URL")
pytestmark = pytest.mark.skipif(not URL, reason="set SHOTSPOT_TEST_DB_URL to run")

GATEWAY = (18.9220, 72.8347)  # Gateway of India, Mumbai (lat, lon)

SEED = """
insert into places (name, city, country, geom, popularity, source, added_at) values
  ('Gateway of India', 'Mumbai', 'India', 'SRID=4326;POINT(72.8347 18.9220)', 50, 'test', now()),
  ('Marine Drive',     'Mumbai', 'India', 'SRID=4326;POINT(72.8230 18.9440)', 90, 'test', now()),
  ('Hawa Mahal',       'Jaipur', 'India', 'SRID=4326;POINT(75.8267 26.9239)', 70, 'test',
   now() - interval '40 days');

insert into productions (title, type, year, source, added_at) values
  ('Film A',   'film',   2019, 'test', now()),
  ('Series B', 'series', 2023, 'test', now() - interval '40 days'),
  ('Secret C', 'film',   2024, 'test', now());

insert into people (name, source) values ('Star One', 'test');

insert into production_people (production_id, person_id, role)
select pr.id, pe.id, 'actor' from productions pr, people pe
where pr.title in ('Film A', 'Secret C');

-- Film A: Gateway + Marine Drive (live). Series B: Hawa Mahal (live).
-- Secret C: Gateway, still pending review, so it must never show.
insert into shots (production_id, place_id, scene_note, status, source)
select pr.id, p.id, pr.title || ' @ ' || p.name,
       case when pr.title = 'Secret C' then 'pending_review' else 'live' end, 'test'
from productions pr join places p on
  (pr.title = 'Film A'   and p.name in ('Gateway of India', 'Marine Drive')) or
  (pr.title = 'Series B' and p.name = 'Hawa Mahal') or
  (pr.title = 'Secret C' and p.name = 'Gateway of India');

-- One old event (shown) and one recent event (hidden: under 30 days old).
insert into public_events (person_id, place_id, event_type, event_date, source)
select pe.id, p.id, 'premiere', current_date - 60, 'test'
from people pe, places p where p.name = 'Marine Drive';
insert into public_events (person_id, place_id, event_type, event_date, source)
select pe.id, p.id, 'concert', current_date - 10, 'test'
from people pe, places p where p.name = 'Hawa Mahal';
"""


@pytest.fixture
def db():
    # A database was given, so a missing driver is an error, never a silent skip.
    import psycopg
    from psycopg.rows import dict_row

    with (
        psycopg.connect(URL, row_factory=dict_row) as conn,
        conn.transaction(force_rollback=True),
    ):
        conn.execute(SEED)
        conn.execute("set local role anon")  # call like a website visitor
        yield conn


def call(db, sql: str, *args) -> list[dict]:
    return db.execute(sql, args).fetchall()


def ids_of(db, table: str, column: str, name: str) -> int:
    # productions and people are public, so the visitor role can look them up
    return db.execute(f"select id from {table} where {column} = %s", (name,)).fetchone()["id"]


def test_nearby_is_nearest_first_and_only_live(db):
    rows = call(db, "select * from nearby(%s, %s, 5000)", *GATEWAY)
    assert [r["place_name"] for r in rows] == ["Gateway of India", "Marine Drive"]
    assert rows[0]["distance_m"] < 1
    assert 2000 < rows[1]["distance_m"] < 3500
    assert {r["title"] for r in rows} == {"Film A"}  # pending "Secret C" never shows


def test_nearby_caps_radius_at_50_km(db):
    rows = call(db, "select * from nearby(%s, %s, 5000000)", *GATEWAY)
    assert "Hawa Mahal" not in {r["place_name"] for r in rows}  # ~900 km away


def test_nearby_rejects_bad_coordinates(db):
    import psycopg

    with pytest.raises(psycopg.errors.InvalidParameterValue):
        call(db, "select * from nearby(%s, %s)", 123.0, 72.8)


def test_explore_area_most_popular_first_with_live_productions(db):
    rows = call(db, "select * from explore_area(72.7, 18.8, 73.0, 19.1)")
    assert [r["name"] for r in rows] == ["Marine Drive", "Gateway of India"]
    gateway = rows[1]
    assert [p["title"] for p in gateway["productions"]] == ["Film A"]
    assert gateway["precision"] == "spot"


def test_explore_area_rejects_an_upside_down_box(db):
    import psycopg

    with pytest.raises(psycopg.errors.InvalidParameterValue):
        call(db, "select * from explore_area(73.0, 18.8, 72.7, 19.1)")


def test_explore_city_ignores_letter_case(db):
    rows = call(db, "select * from explore_city(%s)", "  mumbai ")
    assert {r["name"] for r in rows} == {"Gateway of India", "Marine Drive"}


def test_coverage_counts_reach_the_city_map(db):
    from collections import Counter

    from data_pipeline.coverage import write

    db.execute("reset role")  # the coverage job writes as the server
    db.execute("update places set wikidata_qid = 'Q864862' where name = 'Gateway of India'")
    assert write(db, Counter({"Q864862": 12, "Q0": 3})) == 1  # Q0: not a place here
    db.execute("set local role anon")
    rows = {r["name"]: r["index_photos"] for r in call(db, "select * from explore_city('Mumbai')")}
    assert rows == {"Gateway of India": 12, "Marine Drive": 0}


def test_kept_photos_record_the_consent_wording_they_were_given_under(db):
    import psycopg

    db.execute("reset role")  # only the server writes the upload log
    db.execute(
        "insert into upload_log (model_version, abstained, kept, keep_terms)"
        " values ('v', false, true, 2), ('v', false, true, null)"
    )
    rows = db.execute(
        "select keep_terms from upload_log where model_version = 'v' order by keep_terms"
    ).fetchall()
    assert [r["keep_terms"] for r in rows] == [2, None]
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute(
            "insert into upload_log (model_version, abstained, keep_terms) values ('v', false, 0)"
        )


def test_production_trail_lists_only_live_spots(db):
    film_a = ids_of(db, "productions", "title", "Film A")
    secret = ids_of(db, "productions", "title", "Secret C")
    trail = call(db, "select * from production_trail(%s)", film_a)
    assert {r["place_name"] for r in trail} == {"Gateway of India", "Marine Drive"}
    assert call(db, "select * from production_trail(%s)", secret) == []


def test_person_trail_hides_events_under_30_days_old(db):
    star = ids_of(db, "people", "name", "Star One")
    rows = call(db, "select * from person_trail(%s)", star)
    kinds = sorted((r["kind"], r["place_name"]) for r in rows)
    assert kinds == [
        ("premiere", "Marine Drive"),
        ("shot", "Gateway of India"),
        ("shot", "Marine Drive"),
    ]  # no concert (10 days old), no pending "Secret C" shot


def test_feed_is_newest_first_within_the_window(db):
    rows = call(db, "select * from feed(14)")
    kinds = {(r["item_kind"], r["title"]) for r in rows}
    assert ("shot", "Film A") in kinds
    assert all(r["title"] != "Secret C" for r in rows)  # pending shot never shows
    events = [r["subtitle"] for r in rows if r["item_kind"] == "event"]
    assert events == ["premiere at Marine Drive"]  # the 10-day-old concert stays hidden
    times = [r["added_at"] for r in rows]
    assert times == sorted(times, reverse=True)


def test_feed_filters_by_kind_and_checks_it(db):
    import psycopg

    rows = call(db, "select * from feed(14, 'shot')")
    assert rows and {r["item_kind"] for r in rows} == {"shot"}
    # Titles without a place and places without a title have no map: left out.
    assert call(db, "select * from feed(14, 'place')") == []
    assert call(db, "select * from feed(14, 'production')") == []
    with pytest.raises(psycopg.errors.InvalidParameterValue):
        call(db, "select * from feed(14, 'users')")


def test_feed_shows_shots_first_when_added_together(db):
    # SEED adds everything in one transaction, so most rows share added_at.
    rows = call(db, "select * from feed(14)")
    assert rows[0]["item_kind"] == "shot"
    order = ["shot", "event"]
    for city in ("Mumbai", "Jaipur"):
        kinds = [r["item_kind"] for r in rows if city in (r["subtitle"] or "")]
        assert kinds == sorted(kinds, key=order.index)


def test_feed_lets_cities_take_turns(db):
    # Mumbai has two new shots and Jaipur one: Jaipur must not wait behind Mumbai.
    shots = [r["subtitle"] for r in call(db, "select * from feed(14, 'shot')")]
    cities = [s.split(" · ")[0].split(", ")[-1] for s in shots]
    assert set(cities[:2]) == {"Mumbai", "Jaipur"}


def test_feed_hides_a_city_level_row_when_the_title_has_spots(db):
    with db.transaction():
        db.execute("set local role postgres")
        db.execute("""
            insert into places (name, city, country, geom, precision, source)
            values ('Seoul', 'Seoul', 'South Korea',
                    'SRID=4326;POINT(126.98 37.57)', 'city', 'test');
            insert into shots (production_id, place_id, source)
            select pr.id, p.id, 'test' from productions pr, places p
            where pr.title = 'Film A' and p.name = 'Seoul';
        """)
        db.execute("set local role anon")  # back to a visitor for the checks below
    rows = call(db, "select * from feed(14, 'shot')")
    # Film A has exact spots, so the city-level Seoul row doesn't repeat it.
    film_a = [r for r in rows if r["title"] == "Film A"]
    assert len(film_a) == 1
    assert film_a[0]["subtitle"].endswith(", Mumbai · 1 more place")


def test_feed_shows_each_title_once_and_names_the_country_for_city_only(db):
    with db.transaction():
        db.execute("set local role postgres")
        db.execute("""
            insert into places (name, city, country, geom, precision, source)
            values ('Seoul', 'Seoul', 'South Korea',
                    'SRID=4326;POINT(126.98 37.57)', 'city', 'test');
            insert into productions (title, type, year, source)
            values ('Film D', 'film', 2024, 'test');
            insert into shots (production_id, place_id, source)
            select pr.id, p.id, 'test' from productions pr, places p
            where pr.title = 'Film D' and p.name = 'Seoul';
        """)
        db.execute("set local role anon")
    rows = call(db, "select * from feed(14, 'shot')")
    titles = [r["title"] for r in rows]
    assert len(titles) == len(set(titles))
    assert [r["subtitle"] for r in rows if r["title"] == "Film D"] == ["Seoul, South Korea"]


def test_feed_caps_the_window_at_90_days(db):
    rows = call(db, "select * from feed(100000)")
    assert ("shot", "Series B") in {(r["item_kind"], r["title"]) for r in rows}
    assert len(rows) <= 200


# ---- Detail pages (0008) ---------------------------------------------------------


def test_explore_cities_counts_places_and_live_shots(db):
    rows = {r["city"]: r for r in call(db, "select * from explore_cities()")}
    assert rows["Mumbai"]["places"] == 2
    assert rows["Mumbai"]["shots"] == 2  # Film A twice; pending "Secret C" not counted
    assert rows["Jaipur"]["shots"] == 1
    assert next(iter(rows)) == "Mumbai"  # most shots first


def test_place_detail_has_photo_productions_and_nearby(db):
    gateway = ids_of(db, "places", "name", "Gateway of India")
    with db.transaction():
        db.execute("set local role postgres")
        db.execute(
            "insert into photos (place_id, url, author, licence, commons_id) "
            "values (%s, 'https://upload.wikimedia.org/g.jpg', 'Ann', 'CC BY 4.0', 77)",
            (gateway,),
        )
        db.execute("set local role anon")  # back to a visitor for the checks below
    d = call(db, "select place_detail(%s) as d", gateway)[0]["d"]
    assert d["name"] == "Gateway of India"
    assert d["lat"] == pytest.approx(18.922)
    assert d["photo"]["author"] == "Ann"
    assert [p["title"] for p in d["productions"]] == ["Film A"]  # not the pending one
    assert [n["name"] for n in d["nearby"]] == ["Marine Drive"]


def test_detail_functions_return_null_for_unknown_ids(db):
    for fn in ("place_detail", "production_detail", "person_detail"):
        assert call(db, f"select {fn}(-1) as d")[0]["d"] is None


def test_production_and_person_detail(db):
    film = ids_of(db, "productions", "title", "Film A")
    star = ids_of(db, "people", "name", "Star One")
    p = call(db, "select production_detail(%s) as d", film)[0]["d"]
    assert p["title"] == "Film A" and p["type"] == "film"
    assert p["people"] == [{"id": star, "name": "Star One", "role": "actor", "ord": 2}]
    person = call(db, "select person_detail(%s) as d", star)[0]["d"]
    assert {x["title"] for x in person["productions"]} == {"Film A", "Secret C"}


# ---- /ask search (0009) ---------------------------------------------------------------


def test_ask_search_by_title_place_city_and_type(db):
    rows = call(db, "select * from ask_search(p_production => %s)", "film a")
    assert {r["place_name"] for r in rows} == {"Gateway of India", "Marine Drive"}
    assert call(db, "select * from ask_search(p_place => %s)", "hawa")[0]["title"] == "Series B"
    assert {r["title"] for r in call(db, "select * from ask_search(p_city => %s)", "MUMBAI")} == {
        "Film A"
    }
    assert call(db, "select * from ask_search(p_city => 'Mumbai', p_type => 'series')") == []


def test_ask_search_by_person_names_them(db):
    rows = call(db, "select * from ask_search(p_person => %s)", "star")
    assert {(r["title"], r["person_name"]) for r in rows} == {("Film A", "Star One")}


def test_ask_search_never_shows_pending_spots(db):
    assert call(db, "select * from ask_search(p_production => %s)", "secret") == []


def test_ask_search_finds_a_film_by_its_other_names(db):
    db.execute("reset role")
    db.execute(
        "update productions set title = 'Munna Bhai M.B.B.S.', aliases = %s where title = 'Film A'",
        (["MBMBBS", "कभी खुशी कभी ग़म", "Kabhi Khushi Kabhie Gham"],),
    )
    db.execute("set local role anon")

    def found(name):
        rows = call(db, "select * from ask_search(p_production => %s)", name)
        return {r["title"] for r in rows}

    for name in ("mbmbbs", "munnabhai mbbs", "MUNNA BHAI", "kabhi khushi", "कभी खुशी कभी गम"):
        assert found(name) == {"Munna Bhai M.B.B.S."}, name
    assert found("Kabhi Khushi Kabhi Gham") == {"Munna Bhai M.B.B.S."}  # nearly the spelling
    # Inside another name, or too short to be its start: not that film.
    for name in ("gham", "kab", "kabhi alvida na kehna", "..", "!!"):
        assert found(name) == set(), name


def test_ask_search_needs_a_real_filter_and_escapes_wildcards(db):
    import psycopg

    assert call(db, "select * from ask_search()") == []
    assert call(db, "select * from ask_search(p_production => %s)", "%") == []  # too short
    assert call(db, "select * from ask_search(p_production => %s)", "%%%") == []  # literal %
    assert call(db, "select * from ask_search(p_production => %s)", "_ilm") == []  # literal _
    with pytest.raises(psycopg.errors.InvalidParameterValue):
        call(db, "select * from ask_search(p_city => 'Mumbai', p_type => 'podcast')")


# ---- Least privilege (0010) -------------------------------------------------------------


def test_public_roles_hold_no_dangerous_table_rights(db):
    rows = db.execute(
        """
        select table_name, privilege_type from information_schema.role_table_grants
        where table_schema = 'public' and grantee in ('anon', 'authenticated')
          and privilege_type in ('TRUNCATE', 'REFERENCES', 'TRIGGER')
        """
    ).fetchall()
    assert rows == []


def test_spatial_ref_sys_is_read_only_for_visitors(db):
    writes = db.execute(
        """
        select privilege_type from information_schema.role_table_grants
        where table_name in ('spatial_ref_sys', 'geometry_columns', 'geography_columns')
          and grantee in ('anon', 'authenticated')
          and privilege_type in ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE')
        """
    ).fetchall()
    assert writes == []


def _guard(db, method, path):
    import psycopg

    try:
        with db.transaction():  # a savepoint: a refusal rolls back only this
            db.execute("select set_config('request.method', %s, true)", (method,))
            db.execute("select set_config('request.path', %s, true)", (path,))
            db.execute("select public.api_guard()")
        return "allowed"
    except psycopg.errors.InsufficientPrivilege:
        return "refused"


def test_api_guard_refuses_writes_to_postgis_tables_only(db):
    for method in ("POST", "PATCH", "DELETE", "PUT"):
        assert _guard(db, method, "/spatial_ref_sys") == "refused"
        assert _guard(db, method, "/geometry_columns") == "refused"
    assert _guard(db, "PATCH", "/rest/v1/spatial_ref_sys") == "refused"
    assert _guard(db, "GET", "/spatial_ref_sys") == "allowed"
    # Everything else passes straight through.
    assert _guard(db, "POST", "/rpc/feed") == "allowed"
    assert _guard(db, "POST", "/submissions") == "allowed"
    assert _guard(db, "GET", "/places") == "allowed"
    assert _guard(db, "POST", "/spatial_ref_sys_notes") == "allowed"  # whole names only


def test_api_guard_with_no_request_settings_allows(db):
    db.execute("select public.api_guard()")  # e.g. called outside the data API


# ---- Submissions (0011) ----------------------------------------------------------------


def test_visitors_cannot_write_submissions_directly(db):
    import psycopg

    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.execute(
            "insert into submissions (production_text, place_text) values ('Film A', 'Somewhere')"
        )


def test_article_mentions_are_queued_once(db):
    import psycopg

    with db.transaction():
        db.execute("set local role postgres")
        sql = ("insert into submissions (production_text, place_text, city, origin) "
               "values (%s, %s, 'Los Angeles', 'article')")  # fmt: skip
        db.execute(sql, ("Cliff Booth", "Highland Theatre"))
        with pytest.raises(psycopg.errors.UniqueViolation), db.transaction():
            db.execute(sql, ("CLIFF BOOTH", "highland theatre"))
        db.execute("set local role anon")


# ---- Near Me (0012) ---------------------------------------------------------------------


def test_nearby_places_spots_first_city_level_after(db):
    with db.transaction():
        db.execute("set local role postgres")
        db.execute("""
            insert into places (name, city, country, geom, precision, source)
            values ('Mumbai', 'Mumbai', 'India', 'SRID=4326;POINT(72.83 18.93)', 'city', 'test');
            insert into shots (production_id, place_id, source)
            select pr.id, p.id, 'test' from productions pr, places p
            where pr.title = 'Series B' and p.name = 'Mumbai';
        """)
        db.execute("set local role anon")
    rows = call(db, "select * from nearby_places(%s, %s, 5000)", *GATEWAY)
    assert [(r["name"], r["precision"]) for r in rows] == [
        ("Gateway of India", "spot"),
        ("Marine Drive", "spot"),
        ("Mumbai", "city"),
    ]
    assert rows[0]["distance_m"] < 1
    assert [p["title"] for p in rows[0]["productions"]] == ["Film A"]  # pending one hidden


def test_nearby_places_only_lists_places_with_live_shots_and_checks_input(db):
    import psycopg

    with db.transaction():
        db.execute("set local role postgres")
        db.execute(
            "insert into places (name, city, country, geom, source) values "
            "('Empty Cafe', 'Mumbai', 'India', 'SRID=4326;POINT(72.8348 18.9221)', 'test')"
        )
        db.execute("set local role anon")
    names = {r["name"] for r in call(db, "select * from nearby_places(%s, %s, 1000)", *GATEWAY)}
    assert "Empty Cafe" not in names
    with pytest.raises(psycopg.errors.InvalidParameterValue):
        call(db, "select * from nearby_places(%s, %s)", 91.0, 72.8)


# ---- Bucket list and follows: each person sees only their own --------------------


ALICE = "00000000-0000-4000-8000-00000000000a"
BOB = "00000000-0000-4000-8000-00000000000b"


def as_user(db, user_id):
    db.execute("set local role authenticated")
    db.execute("select set_config('request.jwt.claim.sub', %s, true)", (user_id,))


def test_people_only_see_and_change_their_own_saves_and_follows(db):
    import psycopg

    with db.transaction():
        db.execute("set local role postgres")
        db.execute("insert into auth.users (id) values (%s), (%s)", (ALICE, BOB))
    gateway = ids_of(db, "places", "name", "Gateway of India")
    film = ids_of(db, "productions", "title", "Film A")

    as_user(db, ALICE)
    db.execute("insert into saves (user_id, place_id) values (%s, %s)", (ALICE, gateway))
    db.execute("insert into follows (user_id, production_id) values (%s, %s)", (ALICE, film))
    assert db.execute("select count(*) from saves").fetchone()["count"] == 1

    as_user(db, BOB)
    assert db.execute("select count(*) from saves").fetchone()["count"] == 0  # can't see Alice's
    assert db.execute("select count(*) from follows").fetchone()["count"] == 0
    assert db.execute("delete from saves returning 1").fetchall() == []  # can't delete them
    assert db.execute("update follows set city = 'X' returning 1").fetchall() == []
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.transaction():
        db.execute(
            "insert into saves (user_id, place_id) values (%s, %s)", (ALICE, gateway)
        )  # as Alice

    db.execute("set local role anon")
    with pytest.raises(psycopg.errors.InsufficientPrivilege), db.transaction():
        db.execute("select count(*) from saves")  # signed out: no access at all

    as_user(db, ALICE)
    assert db.execute("select count(*) from saves").fetchone()["count"] == 1  # Alice's still there


def test_list_sentences_stop_being_scene_notes(db):
    from pathlib import Path

    db.execute("reset role")
    shared = "Several films, such as Film A and Series B, have been shot here."
    db.execute(
        "update shots s set scene_note = %s from places p "
        "where p.id = s.place_id and p.name = 'Gateway of India'",
        (shared,),
    )
    db.execute(
        "insert into shots (production_id, place_id, scene_note, status, source) "
        "select pr.id, p.id, %s, 'live', 'test' from productions pr, places p "
        "where pr.title = 'Series B' and p.name = 'Gateway of India'",
        (shared,),
    )
    sql = (
        Path(__file__).parents[1]
        / "db"
        / "migrations"
        / "0015_no_list_sentences_as_scene_notes.sql"
    )
    db.execute(sql.read_text())
    db.execute(sql.read_text())  # safe to run twice
    notes = dict(
        (r["name"], r["scene_note"])
        for r in db.execute(
            "select p.name || '/' || pr.title as name, s.scene_note from shots s "
            "join places p on p.id = s.place_id join productions pr on pr.id = s.production_id"
        ).fetchall()
    )
    assert notes["Gateway of India/Film A"] is None
    assert notes["Gateway of India/Series B"] is None
    assert notes["Marine Drive/Film A"] == "Film A @ Marine Drive"  # its own note stays


def test_feed_says_when_a_place_is_a_whole_city(db):
    with db.transaction():
        db.execute("set local role postgres")
        db.execute("""
            insert into places (name, city, country, geom, precision, source)
            values ('Delhi', 'Delhi', 'India', 'SRID=4326;POINT(77.21 28.61)', 'city', 'test');
            insert into productions (title, type, year, source)
            values ('Nayak', 'film', 1966, 'test');
            insert into shots (production_id, place_id, source)
            select pr.id, p.id, 'test' from productions pr, places p
            where pr.title = 'Nayak' and p.name = 'Delhi';
        """)
        db.execute("set local role anon")
    rows = {r["title"]: r for r in call(db, "select * from feed(14, 'shot')")}
    assert rows["Nayak"]["place_precision"] == "city"
    assert rows["Film A"]["place_precision"] == "spot"


def test_model_stats_shows_visitors_totals_only(db):
    import psycopg

    db.execute("reset role")  # only the server writes the upload log
    rows = [("v2", False, 900, True)] * 4 + [("v2", True, 1100, None), ("v2", False, 1000, False)]
    rows += [("v1", False, 800, None)] * 4  # under 5 searches: left out
    db.cursor().executemany(
        "insert into upload_log (model_version, abstained, latency_ms, feedback)"
        " values (%s, %s, %s, %s)",
        rows,
    )
    db.execute("set local role anon")
    stats = call(db, "select * from model_stats(30)")
    assert [s["model_version"] for s in stats] == ["v2"]
    s = stats[0]
    assert (s["searches"], s["answered"], s["rated"], s["thumbs_up"]) == (6, 5, 5, 4)
    assert s["p50_latency_ms"] == 900
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        db.execute("select * from upload_log")


def test_work_list_names_thin_spots_and_films_with_no_spot(db):
    db.execute("reset role")
    db.execute(
        "insert into places (name, city, country, geom, precision, popularity, source)"
        " values ('Mumbai', 'Mumbai', 'India', 'SRID=4326;POINT(72.87 19.07)', 'city', 1, 't')"
    )
    db.execute("update places set index_photos = 3 where name = 'Gateway of India'")
    db.execute("update places set index_photos = 40 where name = 'Marine Drive'")
    db.execute(
        "insert into shots (production_id, place_id, status, source)"
        " select pr.id, p.id, s, 't' from productions pr, places p,"
        " (values ('Series B', 'live'), ('Secret C', 'pending_review')) v(t, s)"
        " where pr.title = v.t and p.name = 'Mumbai'"
    )
    db.execute("set local role anon")
    out = call(db, "select work_list('Mumbai') as w")[0]["w"]
    # Gateway (3 photos) is thin; Marine Drive (40) isn't; the city itself isn't a spot.
    assert [t["name"] for t in out["thin"]] == ["Gateway of India"]
    assert out["thin"][0]["index_photos"] == 3
    # Series B is "shot in Mumbai" only; Film A has spots; pending Secret C never shows.
    assert [f["title"] for f in out["films"]] == ["Series B"]


def test_ask_search_finds_a_place_by_the_names_people_use(db):
    db.execute("reset role")
    db.execute(
        "insert into places (name, city, country, geom, source, aliases) values "
        "(%s, 'Mumbai', 'India', 'SRID=4326;POINT(72.8354 18.9398)', 'test', %s), "
        "(%s, 'Mumbai', 'India', 'SRID=4326;POINT(72.8160 19.0300)', 'test', '{}'), "
        "('Dadar railway station', 'Mumbai', 'India', 'SRID=4326;POINT(72.843 19.018)',"
        " 'test', '{}')",
        ("Chhatrapati Shivaji Maharaj Terminus", ["CST", "Victoria Terminus"],
         "Bandra\u2013Worli Sea Link"),
    )  # fmt: skip
    db.execute(
        "insert into shots (production_id, place_id, status, source) "
        "select pr.id, p.id, 'live', 'test' from productions pr, places p "
        "where pr.title = 'Film A' and (p.name like 'Chhat%' or p.name like 'Bandra%' "
        "or p.name like 'Dadar%')"
    )
    db.execute("set local role anon")

    def places(name):
        rows = call(db, "select * from ask_search(p_place => %s)", name)
        return {r["place_name"] for r in rows}

    terminus = {"Chhatrapati Shivaji Maharaj Terminus"}
    for name in ("CST", "cst station", "the CST railway station", "Victoria Terminus, Mumbai"):
        assert places(name) == terminus, name
    assert places("Bandra Worli Sea Link") == {"Bandra\u2013Worli Sea Link"}
    assert places("Dadar station") == {"Dadar railway station"}
    assert places("Gateway of India monument") == {"Gateway of India"}
    assert places("Gatway of India") == {"Gateway of India"}  # a slip of the finger
    assert places("station") == {"Dadar railway station"}
    for nothing in ("Eiffel Tower", "Mumbai", "%%%", "the"):
        assert places(nothing) == set(), nothing


def test_a_place_opens_with_its_cover_photo(db):
    pid = ids_of(db, "places", "name", "Marine Drive")
    db.execute("reset role")
    for n, cover in ((1, False), (2, True)):
        db.execute(
            "insert into photos (place_id, url, author, licence, commons_id, source, cover) "
            "values (%s, %s, 'A', 'CC0', %s, 'commons', %s)",
            (pid, f"https://upload.wikimedia.org/{n}.jpg", n, cover),
        )
    db.execute("set local role anon")
    detail = call(db, "select place_detail(%s) as d", pid)[0]["d"]
    assert detail["photo"]["url"].endswith("/2.jpg")
