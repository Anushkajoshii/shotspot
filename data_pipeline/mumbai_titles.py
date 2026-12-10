"""Films shot or set in Mumbai, for extract.py to read for exact filming spots.

ShotSpot now covers one city in depth (ADR-022). Wikidata links almost no
Mumbai film to the spot it was shot at, but English Wikipedia groups about
1,500 film articles under "Films shot in Mumbai" and "Films set in Mumbai",
and their Production sections often name the spot ("the climax was shot at
Haji Ali"). This step lists those titles with their Wikidata ids, films shot
in Mumbai first.

Run it:  uv run python -m data_pipeline.mumbai_titles
Output:  data/processed/mumbai/titles.jsonl (Production rows)
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Iterable, Sequence

from data_pipeline.config import PROCESSED_DIR
from data_pipeline.http import PoliteClient
from data_pipeline.io import write_jsonl
from data_pipeline.models import Production

log = logging.getLogger(__name__)

OUT = PROCESSED_DIR / "mumbai" / "titles.jsonl"
API = "https://en.wikipedia.org/w/api.php"
SOURCE = "wikipedia-category"
# Shot first: their articles are the ones most likely to name a real spot.
CATEGORIES = ("Category:Films shot in Mumbai", "Category:Films set in Mumbai")
MAX_DEPTH = 1  # subcategories such as "Films set in Mumbai by decade", not deeper


def category_members(client: PoliteClient, category: str) -> tuple[list[dict], list[str]]:
    """Article pages (namespace 0) and subcategory titles of one category."""
    pages: list[dict] = []
    subcats: list[str] = []
    params = {
        "action": "query",
        "list": "categorymembers",
        "cmtitle": category,
        "cmtype": "page|subcat",
        "cmlimit": "500",
        "format": "json",
    }
    while True:
        data = client.get_json(API, params=params)
        for m in data.get("query", {}).get("categorymembers", []):
            if m.get("ns") == 14:
                subcats.append(m["title"])
            elif m.get("ns") == 0:
                pages.append(m)
        cont = data.get("continue")
        if not cont:
            return pages, subcats
        params = {**params, **cont}


def wikidata_ids(client: PoliteClient, page_ids: Sequence[int]) -> dict[int, str]:
    """Wikipedia page id -> Wikidata id, 50 pages per request."""
    out: dict[int, str] = {}
    for i in range(0, len(page_ids), 50):
        batch = page_ids[i : i + 50]
        data = client.get_json(
            API,
            params={
                "action": "query",
                "prop": "pageprops",
                "ppprop": "wikibase_item",
                "pageids": "|".join(str(p) for p in batch),
                "format": "json",
            },
        )
        for pid, page in data.get("query", {}).get("pages", {}).items():
            item = page.get("pageprops", {}).get("wikibase_item")
            if item:
                out[int(pid)] = item
    return out


def to_productions(pages: Iterable[dict], qids: dict[int, str]) -> list[Production]:
    """One Production per Wikidata id, in the order first seen. Lists are skipped."""
    out: dict[str, Production] = {}
    for page in pages:
        item = qids.get(page["pageid"])
        title = page["title"]
        if not item or item in out or title.startswith("List of"):
            continue
        out[item] = Production(
            title=title,
            type="film",
            wikidata_qid=item,
            source=SOURCE,
            source_url="https://en.wikipedia.org/wiki/" + title.replace(" ", "_"),
        )
    return list(out.values())


def run(categories: Sequence[str] = CATEGORIES, max_depth: int = MAX_DEPTH) -> int:
    pages: list[dict] = []
    seen: set[str] = set()
    with PoliteClient(min_interval_s=1.0) as client:
        todo = [(c, 0) for c in categories]
        while todo:
            cat, depth = todo.pop(0)
            if cat in seen:
                continue
            seen.add(cat)
            found, subcats = category_members(client, cat)
            pages += found
            if depth < max_depth:
                todo += [(s, depth + 1) for s in subcats]
        qids = wikidata_ids(client, sorted({p["pageid"] for p in pages}))
    titles = to_productions(pages, qids)
    log.info("%d Mumbai titles from %d categories", len(titles), len(seen))
    return write_jsonl(OUT, titles)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--max-depth", type=int, default=MAX_DEPTH)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print(f"Wrote {run(max_depth=args.max_depth)} titles to {OUT}")


if __name__ == "__main__":
    main()
