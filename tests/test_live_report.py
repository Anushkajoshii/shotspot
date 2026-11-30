"""Live report: numbers per model, failed queries and retraining priorities."""

from __future__ import annotations

import csv
from datetime import UTC, datetime, timedelta

from evals import live_report as lr

T0 = datetime(2026, 12, 1, tzinfo=UTC)


def s(i, version="v2", place="Q1", conf=0.9, abstained=False, latency=100, feedback=None, ago=0):
    place_key = None if abstained else place
    when = T0 - timedelta(hours=ago)
    return lr.Search(f"id{i}", version, place_key, conf, abstained, latency, feedback, when)


SEARCHES = [
    s(1, feedback=True),
    s(2, feedback=False),
    s(3, place="Q2", conf=0.5),
    s(4, abstained=True, conf=0.05),
    s(5, version="v1", ago=48, latency=300),
]
NAMES = {"Q1": ("Gateway of India", "Mumbai"), "Q2": ("Downtown Los Angeles", "Los Angeles")}


def test_numbers_per_model_newest_first():
    v2, v1 = lr.by_model(SEARCHES)
    assert v2["model_version"] == "v2" and v1["model_version"] == "v1"
    assert (v2["searches"], v2["answered"], v2["not_known"], v2["rated"], v2["thumbs_up"]) == (
        4,
        3,
        1,
        2,
        1,
    )
    assert v2["p50_ms"] == 100 and v1["p95_ms"] == 300


def test_failure_reasons():
    assert [lr.failure_reason(x) for x in SEARCHES] == [
        None, "thumbs_down", "low_confidence", "not_a_known_spot", None,
    ]  # fmt: skip


def test_priorities_weigh_thumbs_down_twice_and_skip_healthy_places():
    rows = lr.priorities(SEARCHES, NAMES)
    assert [(r["name"], r["priority"]) for r in rows] == [
        ("Gateway of India", 2),
        ("Downtown Los Angeles", 1),
    ]
    assert rows[0]["thumbs_down"] == 1 and rows[1]["mean_confidence"] == 0.5


def test_files_are_written(tmp_path):
    result = lr.write(tmp_path, SEARCHES, NAMES, days=30)
    failed = list(csv.DictReader((tmp_path / "failed_queries.csv").open()))
    assert {r["reason"] for r in failed} == {"thumbs_down", "low_confidence", "not_a_known_spot"}
    assert failed[0]["place"] in {"Gateway of India", "Downtown Los Angeles", ""}
    prio = list(csv.DictReader((tmp_path / "retrain_priorities.csv").open()))
    assert prio[0]["name"] == "Gateway of India"
    report = (tmp_path / "report.md").read_text()
    assert "| `v2` | 4 | 75.0% | 25.0% | 2 | 50.0% | 100 ms | 100 ms |" in report
    assert "No photos are kept" in report
    assert result["failed"] == 3


def test_an_empty_log_still_makes_a_report(tmp_path):
    result = lr.write(tmp_path, [], {}, days=7)
    assert "(no searches yet)" in result["markdown"]
    assert result["failed"] == 0
