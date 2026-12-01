"""Well-known Indian films and series to read for filming spots.

Wikidata links very few Indian titles to the places they were shot at, so
ShotSpot used to find almost nothing for Mumbai, Delhi or Hyderabad. But the
English Wikipedia articles of most well-known Indian films have a
"Production" or "Filming" section that names their locations. This step
lists those titles, most-known first (by how many Wikipedias have an
article), so data_pipeline/extract.py can read their articles.

Run it:  uv run python -m data_pipeline.indian_titles --limit 3000
Output:  data/processed/indian/titles.jsonl (Production rows)
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Iterable, Sequence

from data_pipeline.config import PROCESSED_DIR
from data_pipeline.http import PoliteClient
from data_pipeline.io import write_jsonl
from data_pipeline.models import Production
from data_pipeline.wikidata import _label, _val, qid, sparql

log = logging.getLogger(__name__)

OUT = PROCESSED_DIR / "indian" / "titles.jsonl"
SOURCE = "wikidata"
MIN_SITELINKS = 4  # known well beyond one language's Wikipedia

# Film and television series, made in India (P495 = Q668), with an English
# Wikipedia article (that's what extract.py reads).
TITLES_QUERY = """
SELECT ?item ?itemLabel ?kind ?date ?sitelinks WHERE {{
  VALUES (?class ?kind) {{ (wd:Q11424 "film") (wd:Q5398426 "series") }}
  ?item wdt:P31 ?class ;
        wdt:P495 wd:Q668 ;
        wikibase:sitelinks ?sitelinks .
  FILTER(?sitelinks >= {min_sitelinks})
  ?article schema:about ?item ;
           schema:isPartOf <https://en.wikipedia.org/> .
  OPTIONAL {{ ?item wdt:P577 ?date }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en,mul". }}
}}
ORDER BY DESC(?sitelinks)
LIMIT {limit}
"""


def parse_rows(rows: Iterable[dict]) -> list[Production]:
    """One Production per title (the earliest release year if several)."""
    out: dict[str, Production] = {}
    for row in rows:
        item = qid(row["item"]["value"])
        title = _label(row, "itemLabel")
        if not title or title == item:  # no English name
            continue
        date = _val(row, "date") or ""
        year = int(date[:4]) if date[:4].isdigit() else None
        old = out.get(item)
        if old and (old.year or 9999) <= (year or 9999):
            continue
        out[item] = Production(
            title=title,
            type="series" if _val(row, "kind") == "series" else "film",
            year=year,
            wikidata_qid=item,
            source=SOURCE,
            source_url=f"https://www.wikidata.org/wiki/{item}",
        )
    return list(out.values())


def run(limit: int, min_sitelinks: int = MIN_SITELINKS) -> int:
    with PoliteClient(min_interval_s=2.0) as client:
        rows = sparql(client, TITLES_QUERY.format(limit=limit, min_sitelinks=min_sitelinks))
    titles = parse_rows(rows)
    log.info("%d Indian titles with an English Wikipedia article", len(titles))
    return write_jsonl(OUT, titles)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--limit", type=int, default=3000)
    parser.add_argument("--min-sitelinks", type=int, default=MIN_SITELINKS)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print("Saved:", run(args.limit, args.min_sitelinks), "titles")


if __name__ == "__main__":
    main()
