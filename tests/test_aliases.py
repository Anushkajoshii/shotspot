"""Other names of a title: which are kept, and when one replaces our title."""

from __future__ import annotations

import json

import httpx
import pytest

from data_pipeline import aliases
from data_pipeline.aliases import better_title, fetch, names_of
from data_pipeline.http import PoliteClient
from data_pipeline.load import read_catalog
from tests.test_load import processed, write  # noqa: F401  (fixture)

K3G = {
    "labels": {"en": {"value": "Kabhi Khushi Kabhie Gham"}, "hi": {"value": "कभी ख़ुशी कभी ग़म"}},
    "aliases": {"en": [{"value": "K3G"}, {"value": "KABHI KHUSHI KABHIE GHAM"}, {"value": "!"}]},
    "sitelinks": {"enwiki": {"title": "Kabhi Khushi Kabhie Gham... (2001 film)"}},
}


def test_names_are_kept_once_and_the_article_loses_its_brackets():
    names, article = names_of(K3G)
    assert article == "Kabhi Khushi Kabhie Gham..."
    assert names == ["Kabhi Khushi Kabhie Gham...", "K3G", "कभी ख़ुशी कभी ग़म"]
    assert names_of({"missing": ""}) == ([], None)


@pytest.mark.parametrize(
    ("title", "article", "expected"),
    [
        ("Sometimes Happiness Sometimes Sadness...", "Kabhi Khushi", "Kabhi Khushi"),
        ("Don", "Don: The Chase Begins Again", "Don"),  # the same film, our shorter title
        ("Munnabhai", "Munna Bhai", "Munnabhai"),  # only spaced differently
        ("Film A", None, "Film A"),
    ],
)
def test_only_a_translated_title_is_replaced(title, article, expected):
    assert better_title(title, article) == expected


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Bala (2019 film)", ("Bala", 2019)),
        ("Hero (2015 Hindi film)", ("Hero", 2015)),
        ("83 (film)", ("83", None)),
        ("Golmaal (Marathi film)", ("Golmaal", None)),
        ("Mumbai Diaries (TV series)", ("Mumbai Diaries", None)),
        ("Kaala (Karikaalan)", ("Kaala (Karikaalan)", None)),  # part of the name
        ("2.0", ("2.0", None)),
    ],
)
def test_wikipedias_brackets_come_off_a_title(title, expected):
    assert aliases.split_title(title) == expected


def test_titles_are_asked_for_in_groups():
    asked = []

    def answer(request):
        ids = request.url.params["ids"].split("|")
        asked.append(len(ids))
        return httpx.Response(200, json={"entities": {q: K3G for q in ids}})

    with PoliteClient(
        min_interval_s=0, cache_dir=None, transport=httpx.MockTransport(answer)
    ) as client:
        rows = list(fetch(client, [f"Q{i}" for i in range(120)]))
    assert asked == [50, 50, 20]
    assert len(rows) == 120


def test_an_empty_answer_keeps_the_names_we_have(monkeypatch, tmp_path):
    monkeypatch.setattr(aliases, "OUT", tmp_path / "aliases.jsonl")
    monkeypatch.setattr(aliases, "filmed_titles", lambda: ["Q1"])
    monkeypatch.setattr(aliases, "PLACES_OUT", tmp_path / "places.jsonl")
    monkeypatch.setattr(aliases, "our_places", lambda: ["Q2"])
    monkeypatch.setattr(aliases, "fetch", lambda *_: [])
    aliases.OUT.write_text(json.dumps({"wikidata_qid": "Q1", "names": ["A1"]}))
    assert aliases.main([]) == 1
    assert "A1" in aliases.OUT.read_text()


def test_the_catalogue_gets_the_names(processed):  # noqa: F811
    write(
        processed / "aliases" / "aliases.jsonl",
        [
            {"wikidata_qid": "Q100", "names": ["Chitrapat", "FA"], "article": "Chitrapat"},
            {"wikidata_qid": "Q999", "names": ["Nobody"], "article": None},
        ],
    )
    by_id = {p.wikidata_qid: p for p in read_catalog(processed).productions}
    assert (by_id["Q100"].title, by_id["Q100"].aliases) == ("Chitrapat", ["Film A", "FA"])
    assert by_id["Q200"].aliases is None  # not asked about: the load keeps what is there


def test_places_get_their_everyday_names_and_titles_lose_wikipedias_brackets(processed):  # noqa: F811
    write(
        processed / "aliases" / "places.jsonl",
        [{"wikidata_qid": "Q2", "names": ["Marine Drive", "Sonapur"], "article": "Marine Drive"}],
    )
    films = processed / "wikidata" / "productions.jsonl"
    rows = [json.loads(x) for x in films.read_text().splitlines()]
    rows[0].update(title="Film A (2019 film)", year=None)
    write(films, rows)
    c = read_catalog(processed)
    by_name = {p.name: p.aliases for p in c.places}
    assert by_name["Marine Drive"] == ["Queen's Necklace", "Sonapur"]
    assert by_name["Gateway of India"] is None  # not asked about: the load keeps what is there
    film = next(p for p in c.productions if p.wikidata_qid == rows[0]["wikidata_qid"])
    assert (film.title, film.year) == ("Film A", 2019)
