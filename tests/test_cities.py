"""Wave-2 cities (ADR-035): config, spot lists, the per-city gate and bundle."""

from __future__ import annotations

import json

import numpy as np
import pytest

from data_pipeline import config, mumbai, place_films
from data_pipeline.models import Place


def test_wave2_cities_are_known_but_not_collected_by_the_weekly_job():
    assert [c.slug for c in config.CITIES] == ["mumbai"]
    assert config.city_by_slug("hyderabad").wiki_lang == "te"
    assert config.city_by_slug("chennai").wiki_lang == "ta"
    assert config.city_dir("chennai") == config.PROCESSED_DIR / "chennai"
    with pytest.raises(KeyError, match="hyderabad"):
        config.city_by_slug("pune")


def spot(name, lat, lon, city="Hyderabad", **kw):
    return Place(name=name, city=city, country="India", lat=lat, lon=lon, precision="spot",
                 source="test", wikidata_qid=f"Q{abs(hash(name)) % 10**6}", **kw)  # fmt: skip


def test_a_city_spot_list_uses_its_own_box_and_the_same_rules():
    hyd = config.city_by_slug("hyderabad")
    places = [
        spot("Charminar", 17.3616, 78.4747, popularity=51),
        spot("Ramoji Film City", 17.2543, 78.6808),  # a studio
        spot("Far Away Fort", 18.5, 78.5),  # outside the box
        spot("Gateway of India", 18.92, 72.83, city="Mumbai"),
    ]
    assert [p.name for p in mumbai.spot_list(places, hyd)] == ["Charminar"]


def test_mumbai_spot_list_is_unchanged_without_a_city():
    places = [spot("Marine Drive", 18.94, 72.82, city="Mumbai")]
    assert [p.name for p in mumbai.spot_list(places)] == ["Marine Drive"]


def test_telugu_and_tamil_find_filming_sentences():
    te = "ఈ కోటలో [[పోకిరి (సినిమా)|పోకిరి]] చిత్రీకరణ జరిగింది. [[దస్త్రం:Fort.jpg]] ఇది కోట."
    ta = "இந்த கடற்கரையில் [[அலைபாயுதே]] படப்பிடிப்பு நடந்தது. இது அழகானது."
    assert place_films.filming_sentences(te, "te")[0][1] == ["పోకిరి (సినిమా)"]
    assert place_films.filming_sentences(ta, "ta")[0][1] == ["அலைபாயுதே"]
    murder = "ఇక్కడ హత్య జరిగిన [[కథ]] సినిమా చిత్రీకరణ జరిగింది."
    assert place_films.filming_sentences(murder, "te") == []


def test_a_city_reads_and_writes_its_own_folders():
    assert place_films.out_dir("en") == place_films.OUT_DIR
    assert place_films.out_dir("te", "hyderabad") == config.city_dir("hyderabad") / "place_films_te"
    assert place_films.out_dir("en", "chennai") == config.city_dir("chennai") / "place_films"


def result(n=150, spots=40, r1=0.85, right=0.93, caught=0.97, answered=0.8):
    return {"test_site": {"n_known": n, "n_spots": spots, "recall@1": r1},
            "abstain": {"precision": right, "unknown_caught": caught,
                        "known_answered": answered}}  # fmt: skip


def test_city_gate():
    from evals.mumbai_release import city_gate

    assert city_gate(result()) == []
    misses = city_gate(result(n=60, r1=0.7))
    assert any(m.startswith("test_photos") for m in misses)
    assert any(m.startswith("recall@1") for m in misses)
    assert len(misses) == 2
    # Hardly answering can't pass on precision alone.
    assert city_gate(result(right=1.0, answered=0.06)) == ["known_answered 0.06 < 0.5"]


def test_city_bundle_refuses_another_models_vectors(tmp_path, monkeypatch):
    from ml import city_bundle

    monkeypatch.setattr(city_bundle, "city_dir", lambda slug: tmp_path)
    with pytest.raises(SystemExit, match="--export-index"):
        city_bundle.extra_file("chennai", city_bundle.MODEL)
    np.savez(tmp_path / "index_extra.npz", photo_ids=np.array(["c1"]),
             place_keys=np.array(["Q1"]), vectors=np.zeros((1, 4)),
             model=np.array("other-model"))  # fmt: skip
    with pytest.raises(SystemExit, match="other-model"):
        city_bundle.extra_file("chennai", city_bundle.MODEL)


def test_city_catalogue_shape(tmp_path, monkeypatch):
    from ml import city_bundle

    p = spot("Charminar", 17.36, 78.47).model_dump(mode="json")
    (tmp_path / "places.jsonl").write_text(json.dumps(p) + "\n")
    monkeypatch.setattr(city_bundle, "city_dir", lambda slug: tmp_path)
    cat = city_bundle.catalog("hyderabad")
    entry = cat[p["wikidata_qid"]]
    assert entry["name"] == "Charminar" and entry["productions"] == []
    assert {"lat", "lon", "city", "precision", "source_url"} <= set(entry)


def test_thin_spots_reads_the_named_citys_folder(tmp_path):
    from data_pipeline import mumbai_search

    (tmp_path / "places.jsonl").write_text(
        json.dumps({"wikidata_qid": "Q1", "name": "Charminar"})
        + "\n"
        + json.dumps({"wikidata_qid": "Q2", "name": "Golconda Fort"})
        + "\n"
    )
    (tmp_path / "photos.jsonl").write_text(
        "".join(json.dumps({"place_key": "Q2", "commons_id": i}) + "\n" for i in range(25))
    )
    assert [s["wikidata_qid"] for s in mumbai_search.thin_spots(base=tmp_path)] == ["Q1"]


def test_a_regrown_city_is_judged_on_its_named_test_set(monkeypatch):
    import importlib

    import evals.mumbai_labels
    import evals.mumbai_release

    monkeypatch.setenv("SHOTSPOT_CITY", "chennai")
    monkeypatch.setenv("SHOTSPOT_TESTSET", "chennai-v1.1")
    importlib.reload(evals.mumbai_labels)
    try:
        assert importlib.reload(evals.mumbai_release).FROZEN.name == "chennai-v1.1.json"
        monkeypatch.delenv("SHOTSPOT_TESTSET")
        assert importlib.reload(evals.mumbai_release).FROZEN.name == "chennai-v1.json"
    finally:
        monkeypatch.delenv("SHOTSPOT_CITY")
        importlib.reload(evals.mumbai_labels)
        importlib.reload(evals.mumbai_release)
    assert evals.mumbai_release.FROZEN.name == "mumbai-v1.3.json"


def test_twin_spots_are_closer_than_50_m():
    from evals.mumbai_labels import twin_spots

    places = [
        {"wikidata_qid": "Q1771696", "lat": 17.36160692, "lon": 78.47465723},  # Charminar
        {"wikidata_qid": "Q4900712", "lat": 17.36138889, "lon": 78.47444444},  # 33 m away
        {"wikidata_qid": "Q6466530", "lat": 17.361923, "lon": 78.472842},  # 190 m away
        {"wikidata_qid": "Q0", "lat": None, "lon": None},
    ]
    assert twin_spots(places) == {"Q1771696", "Q4900712"}


def test_search_hits_at_twin_spots_are_not_accepted(tmp_path, monkeypatch):
    from evals import mumbai_eval

    (tmp_path / "places.jsonl").write_text(
        json.dumps({"wikidata_qid": "A", "lat": 17.0, "lon": 78.0})
        + "\n"
        + json.dumps({"wikidata_qid": "B", "lat": 17.0001, "lon": 78.0})
        + "\n"
        + json.dumps({"wikidata_qid": "C", "lat": 17.1, "lon": 78.0})
        + "\n"
    )
    rows = [("s1", "A", 90), ("s2", "C", 90), ("s3", "C", 10)]
    for name in ("search_checks.jsonl", "street_checks.jsonl"):
        (tmp_path / name).write_text(
            "".join(
                json.dumps({"ref_id": r, "place_key": k, "inliers": n}) + "\n" for r, k, n in rows
            )
        )
    monkeypatch.setattr(mumbai_eval, "WORK", tmp_path)
    monkeypatch.setattr(mumbai_eval, "MUMBAI", tmp_path)
    assert mumbai_eval.verified("search_checks.jsonl") == {"s2"}
    assert mumbai_eval.verified("street_checks.jsonl") == {"s1", "s2"}


def test_a_city_borrows_only_the_same_models_calibrator(tmp_path):
    from evals.mumbai_release import borrowed_calibrator

    cal = {"weights": [1.0], "bias": 0.0, "mean": [0.0], "std": [1.0], "threshold": 0.34}
    (tmp_path / "manifest.json").write_text(json.dumps({"model": "m1", "calibration": cal}))
    assert borrowed_calibrator(tmp_path, "m1").threshold == 0.34
    with pytest.raises(SystemExit):
        borrowed_calibrator(tmp_path, "m2")
