"""Write each place's photo count in the live recognition index to Supabase.

The city map marks a spot as recognised from photos only when the index holds
enough photos of it (ADR-022: 10+ photos, 85-92% right first time on the
Mumbai test set; under 5, about a third). Run after a bundle is released:

    make coverage                 # from api/BUNDLE_VERSION's bundle
    make coverage ARGS=--dry-run  # count only, touch nothing

Reads bundles/<version>/index_ids.json, or downloads just that file from the
model store. Every place gets a number (0 when the index has no photo of
it), in one transaction. Uses SUPABASE_DB_URL from the environment or .env,
never printed.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from data_pipeline.config import ROOT

# The bands the eval reports, and the website shows (web/src/lib/explore.ts).
KNOWN = 10
SOME = 5


def band(n: int | None) -> str:
    if n is None:
        return "unknown"
    return "known" if n >= KNOWN else "some" if n >= SOME else "few" if n else "none"


def index_counts(version: str, bundles: Path = ROOT / "bundles") -> Counter[str]:
    path = bundles / version / "index_ids.json"
    if not path.exists():
        from huggingface_hub import hf_hub_download

        from api.release import store

        path = Path(
            hf_hub_download(
                store(),
                f"bundles/{version}/index_ids.json",
                repo_type="dataset",
                token=os.environ.get("HF_TOKEN") or None,
            )
        )
    ids = json.loads(path.read_text())
    if len(ids["place_keys"]) != len(ids["photo_ids"]):
        raise ValueError(f"{path}: place_keys and photo_ids differ in length")
    return Counter(ids["place_keys"])


def write(conn, counts: Counter[str]) -> int:
    """Set index_photos on every place; returns how many places have photos."""
    from psycopg.rows import tuple_row

    with conn.cursor(row_factory=tuple_row) as cur:
        cur.execute("create temp table coverage (qid text primary key, n integer) on commit drop")
        with cur.copy("copy coverage (qid, n) from stdin") as copy:
            for qid, n in counts.items():
                copy.write_row((qid, n))
        cur.execute(
            """
            update places p set index_photos = coalesce(c.n, 0)
            from places q left join coverage c on c.qid = q.wikidata_qid
            where p.id = q.id and p.index_photos is distinct from coalesce(c.n, 0)
            """
        )
        cur.execute("select count(*) from places where index_photos > 0")
        return cur.fetchone()[0]


def main(argv: Sequence[str] | None = None) -> int:
    from api.release import bundle_version

    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--version", default=None, help="bundle version (default: the live one)")
    p.add_argument("--dry-run", action="store_true", help="count only, touch nothing")
    a = p.parse_args(argv)
    version = a.version or bundle_version()
    counts = index_counts(version)
    bands = Counter(band(n) for n in counts.values())
    print(f"{version}: {sum(counts.values())} photos of {len(counts)} places; {dict(bands)}")
    if a.dry_run:
        return 0

    import psycopg
    from dotenv import dotenv_values

    url = os.environ.get("SUPABASE_DB_URL") or dotenv_values(ROOT / ".env").get("SUPABASE_DB_URL")
    if not url:
        print("Set SUPABASE_DB_URL in .env first (Supabase -> Connect -> Session pooler).")
        return 1
    try:
        with psycopg.connect(url, connect_timeout=15) as conn, conn.transaction():
            with_photos = write(conn, counts)
    except psycopg.Error as err:
        print(f"Coverage update failed: {type(err).__name__}. Nothing was changed.")
        return 1
    print(f"Supabase: {with_photos} places have photos in the index.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
