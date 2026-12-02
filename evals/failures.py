"""List the model's real mistakes on the test set, for the failure gallery.

Uses the same place-held-out test photos, index and calibrated "not a known
spot" threshold as evals/run_eval.py, and sorts each test photo into:

  confident_wrong   answered, but with the wrong place (the worst kind)
  unknown_answered  a place that isn't in the database, answered anyway
  missed            the right place wasn't even in the top 5, and it abstained

Each entry carries the query photo, the place it guessed, the reference photo
that matched best, and their Commons credits, so docs/failures.md can show
them side by side (linked from Commons, never copied: ADR-011).

Run it:  uv run python -m evals.failures --model dinov2-small-ft-film
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence

import numpy as np

from data_pipeline.commons import clean_author
from data_pipeline.config import PROCESSED_DIR, ROOT
from data_pipeline.io import read_jsonl
from evals import metrics as M
from evals.run_eval import RESULTS_DIR, unknown_half
from ml import calibrate as C
from ml.datasets import SPLITS_CSV, read_splits
from ml.index import Index


def _photo(p: dict | None) -> dict | None:
    if not p:
        return None
    keep = ("commons_id", "url", "file_name", "licence", "licence_url", "local_path")
    return {**{k: p.get(k) for k in keep}, "author": clean_author(p.get("author") or "")}


def find_failures(model_name: str, per_kind: int = 12) -> dict:
    model_dir = ROOT / "models" / model_name
    index = Index.load(model_dir)
    vectors = np.load(model_dir / "embeddings.npy")
    row_of = {int(pid): i for i, pid in enumerate(np.load(model_dir / "photo_ids.npy"))}
    saved = json.loads((RESULTS_DIR / f"{model_name}.json").read_text())
    cal = C.Calibrator.from_dict(saved["calibration"]["calibrator"])

    places = {}
    for p in read_jsonl(PROCESSED_DIR / "places_merged.jsonl"):
        places[p["wikidata_qid"] or f"{p['name'].lower()}@{p['lat']:.4f},{p['lon']:.4f}"] = p
    photos = {int(p["commons_id"]): p for p in read_jsonl(PROCESSED_DIR / "photos.jsonl")}
    coords = {k: (p["lat"], p["lon"]) for k, p in places.items()}

    queries = []
    for r in read_splits(SPLITS_CSV):
        if r.role != "query" or r.photo_id not in row_of:
            continue
        if r.split == "test":
            queries.append((r, r.place_key))
        elif r.split == "unknown" and unknown_half(r.place_key) == "test":
            queries.append((r, None))  # truth: not a known spot

    hits = index.search(np.stack([vectors[row_of[r.photo_id]] for r, _ in queries]), k_photos=50)
    out: dict[str, list] = {"confident_wrong": [], "unknown_answered": [], "missed": []}
    for (r, truth), h in zip(queries, hits, strict=True):
        if not h:
            continue
        prob = float(cal.proba(cal.signals(h, coords))[0])
        answered = prob >= cal.threshold
        top = h[0]
        top5 = [x.place_key for x in h[:5]]
        if truth is None:
            kind = "unknown_answered" if answered else None
        elif top.place_key == truth:
            kind = None
        elif answered:
            kind = "confident_wrong"
        elif truth not in top5:
            kind = "missed"
        else:
            kind = None
        if not kind:
            continue
        t, g = places.get(truth or r.place_key, {}), places.get(top.place_key, {})
        km = (
            M.haversine_km(t["lat"], t["lon"], g["lat"], g["lon"])
            if t.get("lat") is not None and g.get("lat") is not None
            else None
        )
        rank = top5.index(truth) + 1 if truth in top5 else None
        out[kind].append(
            {
                "query": _photo(photos.get(r.photo_id)),
                "truth": {"key": r.place_key, "name": t.get("name"), "city": t.get("city")},
                "in_database": truth is not None,
                "guess": {"key": top.place_key, "name": g.get("name"), "city": g.get("city")},
                "matched_photo": _photo(photos.get(top.photo_id)),
                "confidence": round(prob, 3),
                "similarity": round(top.score, 3),
                "km_apart": None if km is None else round(km, 2),
                "true_rank_in_top5": rank,
            }
        )
    for v in out.values():
        v.sort(key=lambda x: -x["confidence"])
    counts = {k: len(v) for k, v in out.items()}
    return {
        "model": model_name,
        "threshold": cal.threshold,
        "test_photos": len(queries),
        "counts": counts,
        **{k: v[:per_kind] for k, v in out.items()},
    }


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--model", default="dinov2-small-ft-film")
    parser.add_argument("--per-kind", type=int, default=12)
    args = parser.parse_args(argv)
    result = find_failures(args.model, args.per_kind)
    path = RESULTS_DIR / f"{args.model}-failures.json"
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(f"{result['test_photos']} test photos: {result['counts']} -> {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
