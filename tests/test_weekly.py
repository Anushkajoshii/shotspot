"""The weekly update runner: order, carrying on after a failure, and the report."""

from __future__ import annotations

import json
import sys
import types

import pytest

from data_pipeline import weekly


@pytest.fixture
def fake_steps(monkeypatch, tmp_path):
    """Replace every step with a fake that records its call."""
    calls: list[str] = []
    behaviour: dict[str, object] = {}

    def make(name):
        def main(argv=None):
            calls.append(name if argv is None else f"{name} {' '.join(argv)}")
            outcome = behaviour.get(name, 0)
            if isinstance(outcome, Exception):
                raise outcome
            print(f"{name} did its job")
            return outcome

        return types.SimpleNamespace(main=main)

    for mod, name in (("wikidata", "wikidata"), ("merge", "places"), ("tmdb", "tmdb"),
                      ("extract", "extract"), ("place_films", "place_films"),
                      ("credits", "credits"), ("aliases", "aliases"),
                      ("load", "load")):  # fmt: skip
        monkeypatch.setitem(sys.modules, f"data_pipeline.{mod}", make(name))
        monkeypatch.setattr(f"data_pipeline.{mod}", make(name), raising=False)
    import evals

    monkeypatch.setitem(sys.modules, "evals.drift", make("drift"))
    monkeypatch.setattr(evals, "drift", make("drift"), raising=False)
    monkeypatch.setattr(weekly, "REPORT_DIR", tmp_path / "weekly")
    monkeypatch.setattr(weekly, "PROCESSED_DIR", tmp_path)
    (tmp_path / "places_merged.jsonl").write_text(
        json.dumps(
            {"name": "Gateway of India", "wikidata_qid": "Q1", "city": "Mumbai", "lat": 1, "lon": 2}
        )
        + "\n"
        + json.dumps(
            {"name": "New Cafe", "wikidata_qid": "Q2", "city": "Mumbai", "lat": 1, "lon": 2}
        )
        + "\n"
    )
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({"Q1": {}}))
    return calls, behaviour, catalog


LANGS = [f"place_films --lang {lang} --limit 100" for lang in ("hi", "mr", "gu")]


def test_runs_every_step_in_order_and_reports(fake_steps, tmp_path):
    calls, _, catalog = fake_steps
    assert weekly.main(["--catalog", str(catalog), "--extract-limit", "5"]) == 0
    assert calls == ["wikidata --fresh", "places", "tmdb ", "extract --limit 5",
                     "place_films --limit 200", *LANGS,
                     "tmdb --no-releases", "credits ", "aliases ", "load ", "drift "]  # fmt: skip
    report = json.loads((tmp_path / "weekly" / "report.json").read_text())
    steps = {s["name"]: s for s in report["steps"]}
    assert steps["load"]["summary"] == "load did its job"
    assert (
        steps["index"]["summary"]
        == "1 places not in the live search index yet, e.g. New Cafe (Mumbai)"
    )


def test_a_failed_source_doesnt_stop_the_rest(fake_steps):
    calls, behaviour, catalog = fake_steps
    behaviour["wikidata"] = RuntimeError("Wikidata is down")
    behaviour["tmdb"] = 1
    assert weekly.main(["--catalog", str(catalog)]) == 0
    assert calls[-1] == "drift "
    results = weekly.run(set(), 5, catalog)
    failed = {r.name for r in results if not r.ok}
    assert failed == {"wikidata", "tmdb", "posters"}  # both TMDB passes


def test_a_failed_load_fails_the_job(fake_steps):
    _, behaviour, catalog = fake_steps
    behaviour["load"] = 1
    assert weekly.main(["--catalog", str(catalog)]) == 1


def test_steps_can_be_skipped(fake_steps):
    calls, _, catalog = fake_steps
    weekly.main(["--catalog", str(catalog), "--skip", "wikidata", "--skip", "extract"])
    assert calls == ["places", "tmdb ", "place_films --limit 200", *LANGS,
                     "tmdb --no-releases", "credits ", "aliases ", "load ", "drift "]  # fmt: skip


def test_missing_catalog_is_reported_not_fatal(fake_steps, tmp_path):
    assert weekly.new_places(tmp_path / "nope.json") == (-1, [])
    assert weekly.new_places(None) == (-1, [])


def test_summary_is_a_table(fake_steps):
    _, _, catalog = fake_steps
    text = weekly.markdown(weekly.run({"wikidata"}, 5, catalog))
    assert text.splitlines()[2] == "| Step | | Time | Result |"
    assert "| wikidata | ✅ | 0s | skipped |" in text


def test_one_language_failing_doesnt_stop_the_others():
    seen = []

    def main(argv):
        seen.append(argv[1])
        if argv[1] == "hi":
            raise RuntimeError("Hindi Wikipedia is down")
        return 0

    assert weekly.indic_place_films(main) == 1
    assert seen == ["hi", "mr", "gu"]
