import json

from data_pipeline import credits
from data_pipeline.models import Credit, Person


def _write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def test_asks_only_for_article_titles_without_cast(tmp_path, monkeypatch):
    monkeypatch.setattr(credits, "PROCESSED_DIR", tmp_path)
    monkeypatch.setattr(credits, "OUT_DIR", tmp_path / "credits")
    _write(
        tmp_path / "extract" / "productions.jsonl", [{"wikidata_qid": "Q1"}, {"wikidata_qid": "Q2"}]
    )
    _write(tmp_path / "place_films" / "productions.jsonl", [{"wikidata_qid": "Q3"}])
    _write(tmp_path / "wikidata" / "credits.jsonl", [{"production_qid": "Q2"}])
    asked = []

    def fake(client, qids):
        asked.extend(qids)
        return [Person(name="Prateik", wikidata_qid="Q9", source="wikidata")], [
            Credit(production_qid="Q1", person_qid="Q9", role="actor")
        ]

    monkeypatch.setattr(credits, "fetch_credits", fake)
    assert credits.run() == {"titles": 2, "people": 1, "credits": 1}
    assert asked == ["Q1", "Q3"]  # Q2 already has its cast
