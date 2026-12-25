"""The weekly update: new titles and spots in, feed refreshed (ADR-008).

    make pipeline                          # everything, like the weekly job
    make pipeline ARGS="--skip wikidata"   # leave a step out

Steps, in order. Each one that fails is reported and the next ones run on the
data from the last good run, except the final load, which fails the job:

1. wikidata  new filming locations, titles and cast (asked fresh, not cached)
2. places    merge them with the landmarks
3. tmdb      posters, cast and films now in cinemas
4. extract   filming spots from film articles, the next batch of titles
5. place_films  films named in the articles of places not read yet
   place_films_langs  the same in Hindi, Marathi and Gujarati; these finds wait
             for review (ADR-032)
6. posters   TMDB again, for the titles those articles found (answers are
             cached, so only the new titles are asked about)
7. credits   cast and directors of the titles those articles found
   aliases   the other names of every title and place (Wikidata), so Ask finds them
8. load      everything into Supabase; new rows get added_at = now, which is
             what fills the "New on ShotSpot" feed
9. index     how many places the live search index doesn't know yet. The
             index ships with the model and only changes through the gated
             model release (ADR-014), so this step reports, it never deploys.
10. drift    is the live model getting worse on this week's real searches?
             (evals/drift.py: answered share, confidence and thumbs, this week
             against the 4 weeks before). It reports, it never fails the job.

Writes data/processed/weekly/report.json and a Markdown summary (to the
GitHub job summary when run in Actions).
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import logging
import os
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from data_pipeline.config import PROCESSED_DIR
from data_pipeline.io import read_jsonl

log = logging.getLogger(__name__)

REPORT_DIR = PROCESSED_DIR / "weekly"
PLACE_ARTICLES_PER_RUN = 200  # about 10 minutes at Wikipedia's polite pace
INDIC_LANGS = ("hi", "mr", "gu")
INDIC_ARTICLES_PER_RUN = 100  # per language; places already read are skipped
STEPS = (
    "wikidata",
    "places",
    "tmdb",
    "extract",
    "place_films",
    "place_films_langs",
    "posters",
    "credits",
    "aliases",
    "load",
    "index",
    "drift",
)


@dataclass
class StepResult:
    name: str
    ok: bool
    seconds: float
    summary: str


def _call(fn: Callable[[], int | None]) -> tuple[bool, str]:
    """Run one step, capturing what it prints. A step 'fails' if it raises or returns non-zero."""
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            code = fn()
        ok = code in (None, 0)
    except SystemExit as err:
        ok = err.code in (None, 0)
    except Exception as err:  # report and carry on with last week's data
        log.exception("step failed")
        print(f"{type(err).__name__}: {err}", file=out)
        ok = False
    lines = [ln for ln in out.getvalue().splitlines() if ln.strip()]
    return ok, lines[-1][:300] if lines else ""


def new_places(catalog_path: Path | None) -> tuple[int, list[str]]:
    """Places in the catalogue that the live search index doesn't contain yet."""
    if catalog_path is None or not catalog_path.exists():
        return -1, []
    catalog = json.loads(catalog_path.read_text())
    known = set(catalog.get("places", catalog))
    missing = []
    for p in read_jsonl(PROCESSED_DIR / "places_merged.jsonl"):
        key = p.get("wikidata_qid") or f"{p['name'].lower()}@{p['lat']:.4f},{p['lon']:.4f}"
        if key not in known:
            missing.append(f"{p['name']} ({p['city']})")
    return len(missing), missing


def indic_place_films(main: Callable[[list[str]], int | None]) -> int:
    """Each language in turn; one that fails doesn't stop the others."""
    worst = 0
    for lang in INDIC_LANGS:
        try:
            code = main(["--lang", lang, "--limit", str(INDIC_ARTICLES_PER_RUN)]) or 0
        except Exception:
            log.exception("place_films --lang %s failed", lang)
            code = 1
        worst = max(worst, code)
    return worst


def run(skip: set[str], extract_limit: int, catalog: Path | None) -> list[StepResult]:
    from data_pipeline import aliases, credits, extract, load, merge, place_films, tmdb, wikidata
    from evals import drift

    steps: dict[str, Callable[[], int | None]] = {
        "wikidata": lambda: wikidata.main(["--fresh"]),
        "places": merge.main,
        "tmdb": lambda: tmdb.main([]),
        "extract": lambda: extract.main(["--limit", str(extract_limit)]),
        "place_films": lambda: place_films.main(["--limit", str(PLACE_ARTICLES_PER_RUN)]),
        "place_films_langs": lambda: indic_place_films(place_films.main),
        "posters": lambda: tmdb.main(["--no-releases"]),
        "credits": lambda: credits.main([]),
        "aliases": lambda: aliases.main([]),
        "load": lambda: load.main([]),
        "drift": lambda: drift.main([]),
    }
    results = []
    for name in STEPS:
        if name in skip:
            results.append(StepResult(name, True, 0.0, "skipped"))
            continue
        start = time.monotonic()
        if name == "index":
            n, sample = new_places(catalog)
            ok = True
            summary = (
                "live index catalogue not available"
                if n < 0
                else f"{n} places not in the live search index yet"
                + (f", e.g. {', '.join(sample[:5])}" if sample else "")
            )
        else:
            log.info("== %s", name)
            ok, summary = _call(steps[name])
        results.append(StepResult(name, ok, round(time.monotonic() - start, 1), summary))
        log.info("   %s: %s", "ok" if ok else "FAILED", summary)
    return results


def markdown(results: Sequence[StepResult]) -> str:
    rows = []
    for r in results:
        mark = "✅" if r.ok else "❌"
        rows.append(f"| {r.name} | {mark} | {r.seconds:.0f}s | {r.summary.replace('|', '/')} |")
    return "\n".join(
        [
            f"### Weekly update, {datetime.now(UTC):%d %b %Y}",
            "",
            "| Step | | Time | Result |",
            "|---|---|---|---|",
            *rows,
        ]
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--skip", action="append", default=[], choices=STEPS)
    parser.add_argument("--extract-limit", type=int, default=60)
    parser.add_argument(
        "--catalog", type=Path, help="catalog.json of the live model bundle (for the index check)"
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    results = run(set(args.skip), args.extract_limit, args.catalog)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report = {
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "steps": [asdict(r) for r in results],
    }
    (REPORT_DIR / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    text = markdown(results)
    print(text)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a") as fh:
            fh.write(text + "\n")
    # Only a failed database load fails the job: the website would not change.
    load_ok = next((r.ok for r in results if r.name == "load"), True)
    return 0 if load_ok else 1


if __name__ == "__main__":
    sys.exit(main())
