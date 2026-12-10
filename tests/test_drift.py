"""The weekly drift report, on made-up searches (no database)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from evals.drift import drift
from evals.live_report import Search

NOW = datetime(2026, 12, 14, tzinfo=UTC)


def searches(n, days_ago, answered, conf=0.8, model="v7", feedback=None):
    at = NOW - timedelta(days=days_ago)
    return [
        Search(f"{days_ago}-{i}", model, "Q1", conf, i >= answered, 900, feedback, at)
        for i in range(n)
    ]


def test_steady_when_this_week_looks_like_the_month_before():
    r = drift(searches(30, 2, 24) + searches(60, 15, 48), NOW)
    assert r["status"] == "steady" and "answered 80% of 30" in r["summary"]


def test_flags_fewer_answers_and_lower_confidence():
    r = drift(searches(30, 2, 15, conf=0.55) + searches(60, 15, 48, conf=0.8), NOW)
    assert r["status"] == "drift"
    assert (
        "answered 80% -> 50%" in r["summary"] and "median confidence 0.80 -> 0.55" in r["summary"]
    )


def test_flags_more_thumbs_down_only_with_enough_ratings():
    worse = searches(20, 2, 20, feedback=False) + searches(10, 2, 10, feedback=True)
    r = drift(worse + searches(60, 15, 60, feedback=True), NOW)
    assert "thumbs down 0% -> 67%" in r["summary"]


def test_too_few_searches_or_a_new_model_are_not_compared():
    assert drift(searches(5, 2, 4) + searches(60, 15, 48), NOW)["status"] == "too_few"
    new_model = drift(searches(30, 2, 24, model="v8") + searches(60, 15, 48), NOW)
    assert new_model["status"] == "too_few" and new_model["model_version"] == "v8"
    assert drift(searches(60, 15, 48), NOW)["status"] == "no_searches"
