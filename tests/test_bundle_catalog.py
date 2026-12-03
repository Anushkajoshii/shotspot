"""The catalogue that ships with a model: each place's films, from every source."""

import json

from ml import bundle

GATEWAY = {
    "name": "Gateway of India", "city": "Mumbai", "country": "India", "lat": 18.922,
    "lon": 72.8347, "precision": "spot", "wikidata_qid": "Q864862", "source": "wikidata",
}  # fmt: skip


def _write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def _film(qid, title, year):
    return {"title": title, "type": "film", "year": year, "wikidata_qid": qid, "source": "wikidata"}


def test_the_gateway_of_india_lists_films_read_from_articles(tmp_path, monkeypatch):
    monkeypatch.setattr(bundle, "PROCESSED_DIR", tmp_path)
    _write(tmp_path / "places_merged.jsonl", [GATEWAY])
    # Its films come only from reading Wikipedia: Wikidata names none.
    _write(tmp_path / "wikidata" / "productions.jsonl", [])
    _write(tmp_path / "wikidata" / "shots.jsonl", [])
    _write(tmp_path / "place_films" / "productions.jsonl",
           [_film("Q1", "Don", 1978), _film("Q2", "Parinda", 1989)])  # fmt: skip
    shot = {"place_key": "Q864862", "status": "live", "source": "wikipedia"}
    _write(tmp_path / "place_films" / "shots.jsonl",
           [{**shot, "production_qid": "Q1"}, {**shot, "production_qid": "Q2"},
            {**shot, "production_qid": "Q2"}])  # fmt: skip
    _write(tmp_path / "extract" / "productions.jsonl", [_film("Q3", "Pending", 2020)])
    _write(tmp_path / "extract" / "shots.jsonl",
           [{**shot, "production_qid": "Q3", "status": "pending_review"}])  # fmt: skip

    gateway = bundle.build_catalog()["Q864862"]
    assert [p["title"] for p in gateway["productions"]] == ["Parinda", "Don"]
    assert gateway["productions_total"] == 2
