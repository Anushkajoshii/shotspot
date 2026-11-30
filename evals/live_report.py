"""How the model does on real uploads, and what to fix next.

    make live-report                  # last 30 days
    make live-report ARGS="--days 7"

Reads Supabase's upload_log (one row per search: model version, the place
it answered, how sure it was, how long it took, and the visitor's thumbs up
or down, if any). Photos are never kept (ADR-010), so this works from the
model's answers alone. Writes to build/live/:

- report.md            per model version: searches, answered, "not a known
                       spot", thumbs-up rate, p50/p95 latency (the live
                       numbers for the README)
- failed_queries.csv   every search that went wrong or nearly did: thumbs
                       down, "not a known spot", or a low-confidence answer
- retrain_priorities.csv  places ranked by how much they need attention
                       (thumbs down count twice; low-confidence answers once).
                       The top ones are the first to get more reference
                       photos (make photos) before the next model release.
"""

from __future__ import annotations

import argparse
import csv
import os
import statistics
import sys
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from data_pipeline.config import ROOT

OUT_DIR = ROOT / "build" / "live"
LOW_CONFIDENCE = 0.65  # below this the website calls it a "possible match"


@dataclass
class Search:
    id: str
    model_version: str
    place_key: str | None
    confidence: float | None
    abstained: bool
    latency_ms: int | None
    feedback: bool | None
    created_at: datetime


def pct(n: int, d: int) -> str:
    return f"{100 * n / d:.1f}%" if d else "-"


def percentile(values: list[int], q: float) -> int | None:
    if not values:
        return None
    if len(values) == 1:
        return values[0]
    return round(statistics.quantiles(sorted(values), n=100, method="inclusive")[int(q) - 1])


def by_model(searches: Sequence[Search]) -> list[dict]:
    groups: dict[str, list[Search]] = defaultdict(list)
    for s in searches:
        groups[s.model_version].append(s)
    rows = []
    for version, ss in sorted(
        groups.items(), key=lambda kv: max(s.created_at for s in kv[1]), reverse=True
    ):
        rated = [s for s in ss if s.feedback is not None]
        latencies = [s.latency_ms for s in ss if s.latency_ms is not None]
        rows.append(
            {
                "model_version": version,
                "searches": len(ss),
                "answered": sum(not s.abstained for s in ss),
                "not_known": sum(s.abstained for s in ss),
                "rated": len(rated),
                "thumbs_up": sum(bool(s.feedback) for s in rated),
                "p50_ms": percentile(latencies, 50),
                "p95_ms": percentile(latencies, 95),
            }
        )
    return rows


def failure_reason(s: Search) -> str | None:
    if s.feedback is False:
        return "thumbs_down"
    if s.abstained:
        return "not_a_known_spot"
    if s.confidence is not None and s.confidence < LOW_CONFIDENCE:
        return "low_confidence"
    return None


def priorities(searches: Sequence[Search], names: dict[str, tuple[str, str]]) -> list[dict]:
    per: dict[str, dict] = {}
    for s in searches:
        if s.abstained or not s.place_key:
            continue
        p = per.setdefault(s.place_key, {"place_key": s.place_key, "confidences": []})
        for k in ("shown", "thumbs_up", "thumbs_down", "low_confidence"):
            p.setdefault(k, 0)
        p["shown"] += 1
        p["thumbs_up"] += s.feedback is True
        p["thumbs_down"] += s.feedback is False
        if s.confidence is not None:
            p["confidences"].append(s.confidence)
            p["low_confidence"] += s.confidence < LOW_CONFIDENCE
    rows = []
    for p in per.values():
        name, city = names.get(p["place_key"], ("?", "?"))
        conf = p.pop("confidences")
        score = 2 * p["thumbs_down"] + p["low_confidence"]
        if score == 0:
            continue  # nothing wrong here
        rows.append({**p, "name": name, "city": city,
                     "mean_confidence": round(statistics.fmean(conf), 3) if conf else None,
                     "priority": score})  # fmt: skip
    return sorted(rows, key=lambda r: (-r["priority"], -r["shown"], r["name"]))


def markdown(models: list[dict], failed: int, days: int, top: list[dict]) -> str:
    lines = [
        f"### ShotSpot on real uploads, last {days} days",
        "",
        "| Model | Searches | Answered | Not a known spot | Rated | Thumbs up | p50 | p95 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for m in models:
        lines.append(
            f"| `{m['model_version']}` | {m['searches']} | {pct(m['answered'], m['searches'])} "
            f"| {pct(m['not_known'], m['searches'])} | {m['rated']} "
            f"| {pct(m['thumbs_up'], m['rated'])} "
            f"| {m['p50_ms'] or '-'} ms | {m['p95_ms'] or '-'} ms |"
        )
    if not models:
        lines.append("| (no searches yet) | | | | | | | |")
    lines += ["", f"{failed} searches to look at in `failed_queries.csv`."]
    if top:
        lines += ["", "Places that need attention first (more reference photos):", ""]
        for i, r in enumerate(top[:5], 1):
            lines.append(
                f"{i}. {r['name']}, {r['city']}: {r['thumbs_down']} thumbs down, "
                f"{r['low_confidence']} low-confidence answers"
            )
    lines += ["", "No photos are kept, so these numbers come from the model's answers alone."]
    return "\n".join(lines)


def write(
    out: Path, searches: Sequence[Search], names: dict[str, tuple[str, str]], days: int
) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    models = by_model(searches)
    failed = [(s, r) for s in searches if (r := failure_reason(s))]
    with (out / "failed_queries.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["upload_id", "created_at", "model_version", "reason", "place_key", "place",
                    "city", "confidence", "latency_ms"])  # fmt: skip
        for s, reason in sorted(failed, key=lambda x: x[0].created_at, reverse=True):
            name, city = names.get(s.place_key or "", ("", ""))
            w.writerow([s.id, s.created_at.isoformat(timespec="seconds"), s.model_version, reason,
                        s.place_key or "", name, city, s.confidence, s.latency_ms])  # fmt: skip
    top = priorities(searches, names)
    fields = ["priority", "place_key", "name", "city", "shown", "thumbs_up", "thumbs_down",
              "low_confidence", "mean_confidence"]  # fmt: skip
    with (out / "retrain_priorities.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows({k: r[k] for k in fields} for r in top)
    text = markdown(models, len(failed), days, top)
    (out / "report.md").write_text(text + "\n")
    return {"models": models, "failed": len(failed), "priorities": len(top), "markdown": text}


def fetch(conn, days: int) -> tuple[list[Search], dict[str, tuple[str, str]]]:
    rows = conn.execute(
        """select id::text, model_version, top1_place_key, confidence, abstained, latency_ms,
                  feedback, created_at
           from upload_log where created_at >= now() - make_interval(days => %s)
           order by created_at""",
        (days,),
    ).fetchall()
    searches = [Search(*r) for r in rows]
    keys = sorted({s.place_key for s in searches if s.place_key})
    names = {
        k: (n, c)
        for k, n, c in conn.execute(
            "select wikidata_qid, name, city from places where wikidata_qid = any(%s)", (keys,)
        ).fetchall()
    }
    return searches, names


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--out", type=Path, default=OUT_DIR)
    args = parser.parse_args(argv)
    if not 1 <= args.days <= 3650:
        parser.error("--days must be 1 to 3650")

    import psycopg
    from dotenv import dotenv_values

    url = os.environ.get("SUPABASE_DB_URL") or dotenv_values(ROOT / ".env").get("SUPABASE_DB_URL")
    if not url:
        print("Set SUPABASE_DB_URL in .env first.")
        return 1
    try:
        with psycopg.connect(url, connect_timeout=15) as conn:
            searches, names = fetch(conn, args.days)
    except psycopg.Error as err:
        print(f"Database error: {type(err).__name__}.")
        return 1
    result = write(args.out, searches, names, args.days)
    print(result["markdown"])
    print(f"\nWritten to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
