"""TMDB loader, against a fake TMDB server (no network, no real token)."""

from __future__ import annotations

from datetime import date

import httpx
import pytest

from data_pipeline import tmdb
from data_pipeline.http import PoliteClient
from data_pipeline.models import Production

TOKEN = "eyJ-test-token"


def make_client(routes: dict[str, dict], seen: list[httpx.Request] | None = None) -> PoliteClient:
    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        key = request.url.path.removeprefix("/3")
        if request.url.params.get("external_source"):
            key += "?" + request.url.params["external_source"]
        if "region" in request.url.params:
            key += f"?{request.url.params['region']}-{request.url.params['page']}"
        return httpx.Response(200, json=routes.get(key, {}))

    return PoliteClient(
        min_interval_s=0,
        cache_dir=None,
        transport=httpx.MockTransport(handler),
        headers={"Authorization": f"Bearer {TOKEN}"},
        auth_host="api.themoviedb.org",
    )


def prod(**kw) -> Production:
    base = {
        "title": "Iron Man 2",
        "type": "film",
        "wikidata_qid": "Q205028",
        "imdb_id": "tt1228705",
        "source": "wikidata",
    }
    return Production(**{**base, **kw})


def test_poster_url_only_accepts_a_plain_tmdb_path():
    assert tmdb.poster_url("/abc.jpg") == "https://image.tmdb.org/t/p/w342/abc.jpg"
    for bad in (None, "", "abc.jpg", "/a/b.jpg", "/../x.jpg", "https://evil.example/x.jpg", 5):
        assert tmdb.poster_url(bad) is None


def test_a_film_matches_a_movie_by_imdb_id_and_sends_the_token_as_a_header():
    seen: list[httpx.Request] = []
    client = make_client(
        {"/find/tt1228705?imdb_id": {"movie_results": [{"id": 10138, "poster_path": "/p.jpg"}]}},
        seen,
    )
    m = tmdb.find(client, prod())
    assert m and (m.production_qid, m.tmdb_id, m.poster_url) == (
        "Q205028",
        10138,
        "https://image.tmdb.org/t/p/w342/p.jpg",
    )
    assert seen[0].headers["Authorization"] == f"Bearer {TOKEN}"
    assert TOKEN not in str(seen[0].url)


def test_a_series_never_matches_a_movie_and_falls_back_to_wikidata():
    client = make_client(
        {
            "/find/tt1?imdb_id": {"movie_results": [{"id": 1}]},  # wrong kind
            "/find/Q2?wikidata_id": {"tv_results": [{"id": 93405, "poster_path": None}]},
        }
    )
    m = tmdb.find(client, prod(type="series", wikidata_qid="Q2", imdb_id="tt1"))
    assert m and m.tmdb_id == 93405 and m.poster_url is None


def test_music_videos_and_unknown_titles_are_skipped():
    client = make_client({})
    assert tmdb.find(client, prod(type="music_video")) is None
    assert tmdb.find(client, prod()) is None


def test_credits_keep_top_billed_cast_and_directors():
    answer = {
        "cast": [{"id": i, "name": f"Actor {i}", "order": 20 - i} for i in range(15)],
        "crew": [
            {"id": 100, "name": "Jon Favreau", "job": "Director"},
            {"id": 101, "name": "Someone", "job": "Writer"},
            {"id": 102, "name": "TV Director", "jobs": [{"job": "Director"}]},
            {"id": 103, "name": "", "job": "Director"},  # no name: skipped
        ],
    }
    people, credits = tmdb.credits_from(answer, "film", 10138)
    actors = [c.person_tmdb_id for c in credits if c.role == "actor"]
    assert actors == [14, 13, 12, 11, 10, 9, 8, 7, 6, 5]  # by billing order, max 10
    assert [c.person_tmdb_id for c in credits if c.role == "director"] == [100, 102]
    assert {p.name for p in people} >= {"Jon Favreau", "Actor 14"}
    assert all(c.production_tmdb_id == 10138 and c.production_type == "film" for c in credits)


def test_new_releases_are_recent_unique_and_carry_their_ids(monkeypatch):
    monkeypatch.setattr(tmdb, "RELEASE_PAGES", 1)
    today = date(2026, 11, 30)
    routes = {
        "/movie/now_playing?IN-1": {
            "results": [
                {
                    "id": 1,
                    "title": "New Hindi Film",
                    "release_date": "2026-11-14",
                    "poster_path": "/n.jpg",
                },
                {"id": 2, "title": "Old Rerelease", "release_date": "2001-05-01"},
                {"id": 3, "title": "", "release_date": "2026-11-20"},
                {"id": 4, "title": "No Date", "release_date": ""},
            ]
        },
        "/movie/1/external_ids": {"imdb_id": "tt999", "wikidata_id": "Q999"},
    }
    releases = tmdb.new_releases(make_client(routes), today=today)
    assert [(r.tmdb_id, r.title) for r in releases] == [(1, "New Hindi Film")]
    first = releases[0]
    assert (first.wikidata_qid, first.imdb_id, first.year, first.source) == (
        "Q999",
        "tt999",
        2026,
        "tmdb",
    )
    assert first.poster_url == "https://image.tmdb.org/t/p/w342/n.jpg"
    assert first.source_url == "https://www.themoviedb.org/movie/1"


def test_main_refuses_to_run_without_a_read_token(monkeypatch, capsys):
    monkeypatch.setattr(tmdb, "get_settings", lambda: type("S", (), {"tmdb_api_key": "abc123"})())
    assert tmdb.main([]) == 1
    assert "API Read Access Token" in capsys.readouterr().out


@pytest.mark.parametrize("kind", ["film", "series"])
def test_fetch_credits_uses_the_right_endpoint(kind):
    seen: list[httpx.Request] = []
    tmdb.fetch_credits(make_client({}, seen), kind, 7)
    assert seen[0].url.path == (
        "/3/movie/7/credits" if kind == "film" else "/3/tv/7/aggregate_credits"
    )


def test_pick_trailer_prefers_official_youtube_trailers():
    v = lambda key, type_, official=True, site="YouTube": {  # noqa: E731
        "key": key, "type": type_, "official": official, "site": site,
    }  # fmt: skip
    answer = {
        "results": [
            v("aaaaaaaaaaa", "Clip"),
            v("bbbbbbbbbbb", "Teaser"),
            v("ccccccccccc", "Trailer", official=False),  # fan upload
            v("ddddddddddd", "Trailer", site="Vimeo"),
            v("not-a-real-youtube-id", "Trailer"),
            v("eeeeeeeeeee", "Featurette"),
        ]
    }
    assert tmdb.pick_trailer(answer) == "bbbbbbbbbbb"  # teaser beats clip; others don't count
    answer["results"].append(v("fffffffffff", "Trailer"))
    assert tmdb.pick_trailer(answer) == "fffffffffff"
    assert tmdb.pick_trailer({}) is None


@pytest.mark.parametrize("kind,path", [("film", "/3/movie/7/videos"), ("series", "/3/tv/7/videos")])
def test_fetch_trailer_uses_the_right_endpoint(kind, path):
    seen: list[httpx.Request] = []
    assert tmdb.fetch_trailer(make_client({}, seen), kind, 7) is None
    assert seen[0].url.path == path


def test_titles_found_by_reading_articles_get_posters_too(tmp_path):
    import json

    for d, qid in (("wikidata", "Q1"), ("extract", "Q2"), ("place_films", "Q3")):
        (tmp_path / d).mkdir()
        rows = [
            prod(wikidata_qid=qid, title=f"T{qid}").model_dump(),
            prod(wikidata_qid="Q1").model_dump(),
        ]
        (tmp_path / d / "productions.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    titles = tmdb.our_titles(tmp_path)
    assert sorted(t.wikidata_qid for t in titles) == ["Q1", "Q2", "Q3"]
    assert next(t for t in titles if t.wikidata_qid == "Q1").title == "TQ1"  # Wikidata's own wins


def test_the_second_pass_keeps_last_weeks_new_releases(tmp_path, monkeypatch):
    monkeypatch.setattr(tmdb, "OUT_DIR", tmp_path)
    (tmp_path / "releases.jsonl").write_text(
        '{"title": "X", "type": "film", "source": "tmdb", "tmdb_id": 5}\n'
    )
    seen: list[httpx.Request] = []
    counts = tmdb.run(make_client({}, seen), [], releases=False)
    assert counts["releases"] == 1 and "X" in (tmp_path / "releases.jsonl").read_text()
    assert not any("now_playing" in r.url.path or "discover" in r.url.path for r in seen)


def test_title_search_only_takes_one_exact_title_and_year():
    def client_with(results):
        return make_client({"/search/movie": {"results": results}})

    p = prod(title="Dharavi (2018 film)", imdb_id=None, wikidata_qid="Q9")
    exact = {"id": 7, "title": "Dharavi", "release_date": "2018-03-01", "poster_path": "/d.jpg"}
    m = tmdb.find(client_with([exact, {"id": 8, "title": "Dharavi Bank"}]), p)
    assert m and (m.tmdb_id, m.poster_url) == (7, "https://image.tmdb.org/t/p/w342/d.jpg")
    # Another year's Dharavi, or two exact matches, lend no poster.
    other_year = {**exact, "id": 9, "release_date": "1993-01-01"}
    assert tmdb.find(client_with([other_year]), p) is None
    assert tmdb.find(client_with([exact, {**exact, "id": 10}]), p) is None
    assert tmdb.plain_title("Kalawati") == "kalawati"


def test_the_match_carries_the_release_year():
    hit = {"id": 1, "release_date": "2019-11-07"}
    client = make_client({"/find/tt1228705?imdb_id": {"movie_results": [hit]}})
    assert tmdb.find(client, prod()).year == 2019
    for bad in ("", None, "soon", "0000-00-00"):
        assert tmdb.year_of({"release_date": bad}) is None
