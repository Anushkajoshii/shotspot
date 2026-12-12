"""The private film-frame test set (build plan M14): real frames, measured apart.

Film-look photos (evals/film_look.py) stand in for film frames at scale, but
real frames are the true test. They come only from the owner's own
screenshots, or from visitors' screenshots they chose to give, and are:

  * kept on this computer in data/private/film_frames/ (git ignores data/private),
  * used to measure the model only, never to train it, never shown or published.

labels.csv, one row per frame:

    file,place_key,film,note
    ddlj_0412.jpg,Q864862,Dilwale Dulhania Le Jayenge,wide shot from the sea

`place_key` is the spot's Wikidata id (as in the bundle's catalog.json). A frame
is a query against the whole index: no photographer to leave out.

    make film-frames                  # count, check and score the live bundle
    make film-frames ARGS="--bundle bundles/<version>"
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRAMES_DIR = ROOT / "data" / "private" / "film_frames"
LABELS = FRAMES_DIR / "labels.csv"
MIN_FRAMES = 20  # fewer and one frame moves the number by 5+ points: report, don't gate


def load(catalog: dict | None = None, labels: Path = LABELS) -> tuple[list[dict], list[str]]:
    """Frames that exist and name a spot (in the catalog, when given); and problems."""
    if not labels.exists():
        return [], []
    rows, problems = [], []
    with labels.open(newline="") as fh:
        for n, r in enumerate(csv.DictReader(fh), start=2):
            name = (r.get("file") or "").strip()
            key = (r.get("place_key") or "").strip()
            path = labels.parent / name
            if not name or "/" in name or "\\" in name or not path.is_file():
                problems.append(f"line {n}: no frame file {name!r}")
            elif not key.startswith("Q"):
                problems.append(f"line {n}: place_key {key!r} is not a Wikidata id")
            elif catalog is not None and key not in catalog:
                problems.append(f"line {n}: {key} is not a spot in this bundle")
            else:
                rows.append({"path": path, "place_key": key, "film": (r.get("film") or "").strip()})
    return rows, problems


def summarise(results: Sequence[tuple[bool, bool, bool]]) -> dict:
    """(top1 right, in top 5, answered) per frame -> the numbers we report."""
    n = len(results)
    if n == 0:
        return {"n": 0}
    answered = [r for r in results if r[2]]
    return {
        "n": n,
        "recall@1": sum(r[0] for r in results) / n,
        "recall@5": sum(r[1] for r in results) / n,
        "answered": len(answered) / n,
        "right_answers": (sum(r[0] for r in answered) / len(answered)) if answered else None,
        "gated": n >= MIN_FRAMES,
    }


def score(bundle: Path, rows: Sequence[dict]) -> dict:
    """Score frames through the API's own code path (ONNX model, index, calibration)."""
    from api.recognise import Recogniser
    from ml.preprocess import open_image

    r = Recogniser.from_bundle(bundle, threads=2)
    out = []
    for row in rows:
        hits = r.index.search(r.embed([open_image(row["path"].read_bytes())]))[0]
        ranked = [h.place_key for h in hits]
        out.append(
            (
                bool(ranked) and ranked[0] == row["place_key"],
                row["place_key"] in ranked[:5],
                r.confidence(hits) >= r.threshold,
            )
        )
    return summarise(out)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--bundle", type=Path, help="default: the live bundle (api/BUNDLE_VERSION)")
    a = p.parse_args(argv)
    bundle = a.bundle or ROOT / "bundles" / (ROOT / "api" / "BUNDLE_VERSION").read_text().strip()
    catalog = json.loads((bundle / "catalog.json").read_text())
    rows, problems = load(catalog)
    for line in problems:
        print(line)
    if not rows:
        print(f"No film frames yet. Put screenshots and labels.csv in {FRAMES_DIR}")
        print("(the top of evals/film_frames.py says how).")
        return 1 if problems else 0
    result = score(bundle, rows)
    print(json.dumps({"bundle": bundle.name, **result}, indent=2))
    if not result["gated"]:
        print(f"Only {result['n']} frames: reported, not gated (needs {MIN_FRAMES}).")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
