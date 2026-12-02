"""Cast and directors for titles that article reading found.

wikidata.py asks for the cast (P161), singers (P175) and directors (P57) of
the titles it finds near each city. Titles found later by reading articles
(extract.py, place_films.py) came without them, so their pages said
"No cast listed yet". This step asks Wikidata for exactly those titles.

Run it:  uv run python -m data_pipeline.credits
Output:  data/processed/credits/{people,credits}.jsonl
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence

from data_pipeline.config import PROCESSED_DIR
from data_pipeline.http import PoliteClient
from data_pipeline.io import read_jsonl, write_jsonl
from data_pipeline.wikidata import fetch_credits

log = logging.getLogger(__name__)

OUT_DIR = PROCESSED_DIR / "credits"
ARTICLE_DIRS = ("extract", "place_films")


def _qids(path, key: str) -> set[str]:
    return {r[key] for r in read_jsonl(path) if r.get(key)} if path.exists() else set()


def titles_without_credits() -> list[str]:
    """Article titles with no cast or director from the city step."""
    found = set().union(
        *(_qids(PROCESSED_DIR / d / "productions.jsonl", "wikidata_qid") for d in ARTICLE_DIRS)
    )
    credited = _qids(PROCESSED_DIR / "wikidata" / "credits.jsonl", "production_qid")
    return sorted(found - credited)


def run() -> dict[str, int]:
    qids = titles_without_credits()
    log.info("Asking Wikidata for the cast of %d titles", len(qids))
    with PoliteClient(min_interval_s=1.0) as client:
        people, credits = fetch_credits(client, qids) if qids else ([], [])
    return {
        "titles": len(qids),
        "people": write_jsonl(OUT_DIR / "people.jsonl", people),
        "credits": write_jsonl(OUT_DIR / "credits.jsonl", credits),
    }


def main(argv: Sequence[str] | None = None) -> None:
    argparse.ArgumentParser(description=__doc__.split("\n")[0]).parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    print(run())


if __name__ == "__main__":
    main()
