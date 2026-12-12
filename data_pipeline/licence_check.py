"""Every record ShotSpot shows, indexes or measures with must carry a licence
that lets anyone, including a business, reuse it (build plan M13).

Allowed: CC0, public domain (and Flickr's "No restrictions"), CC BY and CC BY-SA
of any version or port. Never NC, ND, "all rights reserved", a missing licence,
or a TMDB still (TMDB's terms don't cover training or measuring on its images).
Visitor photos are allowed only by their per-photo consent (ADR-020).

    make licence-check            # every local record, and the live bundle
    make licence-check ARGS=--committed   # only files in git (what CI runs)
    make promote BUNDLE=...               # runs it on that bundle first

Exits 1 and lists each failing record.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MUMBAI = ROOT / "data" / "processed" / "mumbai"

ALLOWED = re.compile(
    r"^(CC0|Public domain|No restrictions|Attribution"
    r"|CC BY(-SA)? \d\.\d( [a-z]{2})?)$"
)
NOT_ALLOWED = re.compile(r"\b(NC|ND)\b|noncommercial|noderiv|all rights reserved", re.I)
TEST_SET = ROOT / "evals" / "testset" / "mumbai-v1.3.json"
KEY_OF = {"search.jsonl": "ref_id", "mapillary.jsonl": "photo_id"}
WEB_PHOTOS = [ROOT / "web/src/lib/covers.json", ROOT / "web/src/lib/samples.json"]


def allowed(licence: object) -> bool:
    return (
        isinstance(licence, str)
        and bool(ALLOWED.match(licence.strip()))
        and not NOT_ALLOWED.search(licence)
    )


def read_jsonl(path: Path) -> Iterator[dict]:
    with path.open() as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def check_records(name: str, rows: Iterable[dict], key: str) -> list[str]:
    """Problems with a list of records, each naming the file and record."""
    return [
        f"{name}: {r.get(key, '?')} has licence {r.get('licence')!r}"
        for r in rows
        if not allowed(r.get("licence"))
    ]


def check_test_set(path: Path) -> list[str]:
    """No query in the frozen test set may be a TMDB still."""
    fz = json.loads(path.read_text())
    return [
        f"{path.name}: query {q.get('id', q.get('index', '?'))} is a TMDB still"
        for q in fz["queries"]
        if q.get("source") == "stills"
    ]


def licences_by_index_id() -> dict[str, str | None]:
    """The licence of every photo a bundle may index, by its index id."""
    out: dict[str, str | None] = {}
    for f in (ROOT / "data/processed/photos.jsonl", MUMBAI / "photos.jsonl"):
        if f.exists():
            for r in read_jsonl(f):
                out[str(r["commons_id"])] = r.get("licence")
    if (MUMBAI / "search.jsonl").exists():
        for r in read_jsonl(MUMBAI / "search.jsonl"):
            out[r["ref_id"]] = r.get("licence")  # "s" Commons, "o" Openverse
    if (MUMBAI / "mapillary.jsonl").exists():
        for r in read_jsonl(MUMBAI / "mapillary.jsonl"):
            out[f"m{r['photo_id']}"] = r.get("licence")
    return out


def check_bundle(bundle: Path, licences: dict[str, str | None]) -> list[str]:
    """Every photo in a bundle's index must be one we hold an allowed licence for.
    Visitor photos ("k" ids) are in only with their owner's tick (ADR-020)."""
    ids = json.loads((bundle / "index_ids.json").read_text())["photo_ids"]
    problems = []
    for pid in map(str, ids):
        if pid.startswith("k") and len(pid) == 17:
            continue
        if pid not in licences:
            problems.append(f"{bundle.name}: indexed photo {pid} has no licence record")
        elif not allowed(licences[pid]):
            problems.append(f"{bundle.name}: indexed photo {pid} has licence {licences[pid]!r}")
    return problems


def live_bundle() -> Path | None:
    version = (ROOT / "api" / "BUNDLE_VERSION").read_text().strip()
    path = ROOT / "bundles" / version
    return path if (path / "index_ids.json").exists() else None


def run(committed_only: bool, bundle: Path | None = None) -> list[str]:
    problems = check_test_set(TEST_SET)
    for f in WEB_PHOTOS:
        problems += check_records(f.name, json.loads(f.read_text()), "slug")
    if committed_only:
        return problems
    for f in (
        ROOT / "data/processed/photos.jsonl",
        MUMBAI / "photos.jsonl",
        MUMBAI / "search.jsonl",
        MUMBAI / "mapillary.jsonl",
    ):
        if f.exists():
            key = KEY_OF.get(f.name, "commons_id")
            problems += check_records(str(f.relative_to(ROOT)), read_jsonl(f), key)
    bundle = bundle or live_bundle()
    if bundle is not None:
        problems += check_bundle(bundle, licences_by_index_id())
    return problems


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--committed", action="store_true", help="only files in git (CI)")
    p.add_argument("--bundle", type=Path, help="the bundle to check (default: the live one)")
    args = p.parse_args(argv)
    problems = run(args.committed, args.bundle)
    for line in problems:
        print(line)
    print(f"licence check: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
