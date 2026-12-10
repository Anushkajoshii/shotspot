"""Drift report: is the live model getting worse on this week's photos?

    make drift              # also runs as the weekly job's last step

Compares the last 7 days of real searches with the 4 weeks before, for the
model that answered this week (a new model has no baseline yet). It reads
only the upload log's answers: confidence, "not a known spot" and thumbs, never
a photo (ADR-010).

A drop is flagged when both weeks have enough searches to tell
(MIN_SEARCHES) and:
- the share answered fell by DROP_ANSWERED or more (more "not a known spot"
  means photos look less like the reference photos: new kinds of photo,
  seasons, construction), or
- the median confidence of answers fell by DROP_CONFIDENCE or more, or
- the thumbs-down share of rated answers rose by RISE_THUMBS_DOWN or more.

The report never fails the weekly job: it is a signal to look at
`make live-report`'s failed queries, not an alarm.
"""

from __future__ import annotations

import argparse
import os
import statistics
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from evals.live_report import Search, fetch

RECENT_DAYS = 7
BASELINE_DAYS = 28
MIN_SEARCHES = 20
DROP_ANSWERED = 0.10
DROP_CONFIDENCE = 0.10
RISE_THUMBS_DOWN = 0.15


@dataclass
class Window:
    searches: int
    answered: float | None
    confidence: float | None  # median, of answers
    thumbs_down: float | None  # share of rated answers
    rated: int


def window(ss: Sequence[Search]) -> Window:
    answers = [s for s in ss if not s.abstained]
    conf = [s.confidence for s in answers if s.confidence is not None]
    rated = [s for s in ss if s.feedback is not None]
    return Window(
        searches=len(ss),
        answered=len(answers) / len(ss) if ss else None,
        confidence=statistics.median(conf) if conf else None,
        thumbs_down=sum(not s.feedback for s in rated) / len(rated) if rated else None,
        rated=len(rated),
    )


def drift(searches: Sequence[Search], now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    split = now - timedelta(days=RECENT_DAYS)
    start = split - timedelta(days=BASELINE_DAYS)
    recent_all = [s for s in searches if s.created_at >= split]
    if not recent_all:
        return {"status": "no_searches", "summary": "no searches in the last 7 days"}
    model = Counter(s.model_version for s in recent_all).most_common(1)[0][0]
    recent = window([s for s in recent_all if s.model_version == model])
    base = window(
        [s for s in searches if start <= s.created_at < split and s.model_version == model]
    )
    out = {"model_version": model, "recent": recent.__dict__, "baseline": base.__dict__}
    if recent.searches < MIN_SEARCHES or base.searches < MIN_SEARCHES:
        out |= {
            "status": "too_few",
            "summary": f"{model}: {recent.searches} searches this week, {base.searches} "
            f"in the 4 weeks before; {MIN_SEARCHES} each are needed to compare",
        }
        return out
    flags = []
    if base.answered - recent.answered >= DROP_ANSWERED:  # type: ignore[operator]
        flags.append(f"answered {base.answered:.0%} -> {recent.answered:.0%}")
    if (
        base.confidence is not None
        and recent.confidence is not None
        and base.confidence - recent.confidence >= DROP_CONFIDENCE
    ):
        flags.append(f"median confidence {base.confidence:.2f} -> {recent.confidence:.2f}")
    if (
        base.thumbs_down is not None
        and recent.thumbs_down is not None
        and min(base.rated, recent.rated) >= 10
        and recent.thumbs_down - base.thumbs_down >= RISE_THUMBS_DOWN
    ):
        flags.append(f"thumbs down {base.thumbs_down:.0%} -> {recent.thumbs_down:.0%}")
    out["flags"] = flags
    out["status"] = "drift" if flags else "steady"
    out["summary"] = (
        f"{model}: possible drift ({'; '.join(flags)}); look at make live-report"
        if flags
        else f"{model}: steady, answered {recent.answered:.0%} of {recent.searches} searches "
        f"(was {base.answered:.0%})"
    )
    return out


def main(argv: Sequence[str] | None = None) -> int:
    argparse.ArgumentParser(description=__doc__.split("\n")[0]).parse_args(argv)
    import psycopg
    from dotenv import dotenv_values

    from data_pipeline.config import ROOT

    url = os.environ.get("SUPABASE_DB_URL") or dotenv_values(ROOT / ".env").get("SUPABASE_DB_URL")
    if not url:
        print("Set SUPABASE_DB_URL in .env first.")
        return 1
    try:
        with psycopg.connect(url, connect_timeout=15) as conn:
            searches, _ = fetch(conn, RECENT_DAYS + BASELINE_DAYS)
    except psycopg.Error as err:
        print(f"Database error: {type(err).__name__}.")
        return 1
    print(drift(searches)["summary"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
