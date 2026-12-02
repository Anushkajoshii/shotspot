"""Evaluate a model + index bundle on the place-held-out test set.

What it does:
  1. Searches every val and test query photo against the index.
  2. Picks the "not a known spot" threshold on **val** (never on test).
  3. Reports on **test**: Recall@1/5, mAP@5, median distance error,
     abstain precision, wrong-but-confident rate, and latency on CPU.
  4. Saves results to evals/results/ and logs them to MLflow.

Film frames you label yourself go in evals/testset/labels.csv with
kind=film (images in evals/testset/images/, which git ignores). They are
reported as their own column, because the gap between film frames and
site photos is the problem ShotSpot sets out to close.

Run it:  uv run python -m evals.run_eval --model dinov2-small
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import os
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from data_pipeline.config import PROCESSED_DIR, ROOT
from data_pipeline.io import read_jsonl
from evals import metrics as M
from evals.film_look import make_film_look_copy
from ml import calibrate as C
from ml.datasets import SPLITS_CSV, Row, read_splits, stable_fraction
from ml.embed import embed_in_subprocess
from ml.index import Index

log = logging.getLogger(__name__)

TESTSET_DIR = ROOT / "evals" / "testset"
LABELS_CSV = TESTSET_DIR / "labels.csv"
RESULTS_DIR = ROOT / "evals" / "results"
FILM_LOOK_DIR = PROCESSED_DIR / "film_look"
TOP_K = 5


@dataclass
class Query:
    image_id: str
    place_key: str | None  # None = a place not in the database
    kind: str  # site | film | unknown
    vector: np.ndarray


def unknown_half(place_key: str) -> str:
    """Unknown places are shared out between val and test, by place."""
    return "val" if stable_fraction(place_key, salt="unknown-half") < 0.5 else "test"


def write_labels(rows: Sequence[Row], path: Path = LABELS_CSV) -> int:
    """Test set v1: the test site photos and the test half of the unknown photos.

    Keeps any film-frame rows you have added by hand.
    """
    film_rows = []
    if path.exists():
        with path.open(newline="") as fh:
            film_rows = [r for r in csv.DictReader(fh) if r["kind"] == "film"]
    out = []
    for r in rows:
        if r.role != "query":
            continue
        if r.split == "test":
            out.append(
                {
                    "image_id": f"commons:{r.photo_id}",
                    "place_key": r.place_key,
                    "kind": "site",
                    "file": r.path,
                }
            )
        elif r.split == "unknown" and unknown_half(r.place_key) == "test":
            out.append(
                {
                    "image_id": f"commons:{r.photo_id}",
                    "place_key": "",
                    "kind": "unknown",
                    "file": r.path,
                }
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["image_id", "place_key", "kind", "file"])
        w.writeheader()
        w.writerows(out + film_rows)
    return len(out) + len(film_rows)


def _queries_from_splits(rows, vectors, row_of, split) -> list[Query]:
    out = []
    for r in rows:
        if r.role != "query" or r.photo_id not in row_of:
            continue
        vec = vectors[row_of[r.photo_id]]
        if r.split == split:
            out.append(Query(f"commons:{r.photo_id}", r.place_key, "site", vec))
        elif r.split == "unknown" and unknown_half(r.place_key) == split:
            out.append(Query(f"commons:{r.photo_id}", None, "unknown", vec))
    return out


def _film_queries(embedder_name: str) -> list[Query]:
    if not LABELS_CSV.exists():
        return []
    with LABELS_CSV.open(newline="") as fh:
        film = [r for r in csv.DictReader(fh) if r["kind"] == "film"]
    film = [r for r in film if (TESTSET_DIR / r["file"]).exists()]
    if not film:
        return []
    vecs, _ = embed_in_subprocess(embedder_name, [TESTSET_DIR / r["file"] for r in film])
    return [
        Query(r["image_id"], r["place_key"] or None, "film", v)
        for r, v in zip(film, vecs, strict=True)
    ]


def _film_look_queries(rows: Sequence[Row], embedder_name: str) -> list[Query]:
    """Test site photos with a simulated film look (see evals/film_look.py)."""
    picked = [r for r in rows if r.split == "test" and r.role == "query"]
    paths = [
        make_film_look_copy(ROOT / r.path, FILM_LOOK_DIR / f"{r.photo_id}.jpg", str(r.photo_id))
        for r in picked
    ]
    if not paths:
        return []
    vecs, _ = embed_in_subprocess(embedder_name, paths)
    return [
        Query(f"filmlook:{r.photo_id}", r.place_key, "film_look", v)
        for r, v in zip(picked, vecs, strict=True)
    ]


_COORDS: dict[int, dict] = {}


def _feats(hits, places: dict[str, dict]) -> np.ndarray:
    if id(places) not in _COORDS:
        _COORDS.clear()
        _COORDS[id(places)] = {k: (p["lat"], p["lon"]) for k, p in places.items() if "lat" in p}
    return C.features(hits, coords=_COORDS[id(places)], same_site_km=C.SAME_SITE_KM)


def score(index: Index, queries: list[Query], places: dict[str, dict]) -> dict:
    if not queries:
        return {"n": 0}
    hits = index.search(np.stack([q.vector for q in queries]), k_photos=50)
    known = [(q, h) for q, h in zip(queries, hits, strict=True) if q.place_key]
    unknown = [(q, h) for q, h in zip(queries, hits, strict=True) if not q.place_key]
    truths = [q.place_key for q, _ in known]
    rankings = [[x.place_key for x in h] for _, h in known]
    dist = []
    for q, h in known:
        t, p = places.get(q.place_key), places.get(h[0].place_key) if h else None
        if t and p:
            dist.append(M.haversine_km(t["lat"], t["lon"], p["lat"], p["lon"]))
    hits1 = [float(t in r[:1]) for t, r in zip(truths, rankings, strict=True)]
    hits5 = [float(t in r[:5]) for t, r in zip(truths, rankings, strict=True)]
    by_city: dict[str, list[float]] = {}
    for (q, _), h in zip(known, hits1, strict=True):
        city = places.get(q.place_key, {}).get("city", "Unknown")
        by_city.setdefault(city, []).append(h)
    return {
        "n": len(queries),
        "n_known": len(known),
        "n_places": len({q.place_key for q, _ in known}),
        "n_unknown": len(unknown),
        "recall@1": M.recall_at_k(truths, rankings, 1),
        "recall@1_ci95": M.bootstrap_ci(hits1),
        "recall@5": M.recall_at_k(truths, rankings, 5),
        "recall@5_ci95": M.bootstrap_ci(hits5),
        "recall@1_by_city": {
            c: {"n": len(v), "recall@1": sum(v) / len(v)} for c, v in sorted(by_city.items())
        },
        "map@5": M.map_at_k(truths, rankings, 5),
        "median_km_error": M.median(dist),
        "_known_scores": [h[0].score if h else 0.0 for _, h in known],
        "_known_correct": [bool(h) and h[0].place_key == q.place_key for q, h in known],
        "_unknown_scores": [h[0].score if h else 0.0 for _, h in unknown],
        # Calibration signals (ml/calibrate.py): known queries first, then unknown.
        "_features": [_feats(h, places) for _, h in known]
        + [_feats(h, places) for _, h in unknown],
    }


def measure_latency(index: Index, model_name: str, paths: Sequence[Path], n: int = 30) -> dict:
    """Time per photo, one at a time, on CPU: load + embed, plus search.

    Embedding runs in a child process (PyTorch and FAISS can't share one on
    macOS) and is timed per image there; the search is timed here; each
    photo's total is the sum of its two parts.
    """
    vecs, embed_ms = embed_in_subprocess(model_name, list(paths[:n]), device="cpu", time_each=True)
    times = []
    for vec, e_ms in zip(vecs, embed_ms or [], strict=True):
        t0 = time.perf_counter()
        index.search(vec[None, :], k_photos=50)
        times.append(e_ms + 1000 * (time.perf_counter() - t0))
    return {
        "latency_p50_ms": M.percentile(times, 50),
        "latency_p95_ms": M.percentile(times, 95),
        "latency_device": "cpu",
        "latency_threads": os.cpu_count(),
    }


def _labels(block: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Features, 'top answer is right', and 'photo is of a known place', in one order."""
    x = np.stack(block["_features"])
    correct = np.array(block["_known_correct"] + [False] * block["n_unknown"])
    known = np.array([True] * block["n_known"] + [False] * block["n_unknown"])
    return x, correct, known


def calibrate_on_val(val: dict, test: dict, target_precision: float) -> dict:
    """Fit the calibrator and choose its threshold on VAL; report on TEST once."""
    xv, yv, _ = _labels(val)
    xt, yt, kt = _labels(test)
    cal = C.fit(xv, yv)
    cal.same_site_km = C.SAME_SITE_KM  # how the margin feature was measured
    pv, pt = cal.proba(xv), cal.proba(xt)
    cal.threshold = C.threshold_for_precision(pv, yv, target_precision)
    cal.target_precision = target_precision
    ece, reliability = C.expected_calibration_error(pt, yt)
    test_report = C.precision_coverage(pt, yt, kt, cal.threshold)
    test_report.update(
        {
            "wrong_but_confident": 1 - test_report["precision"],
            "auroc_known_vs_unknown": M.auroc(list(pt[kt]), list(pt[~kt])),
            "auroc_answer_is_right": M.auroc(list(pt[yt]), list(pt[~yt])),
            "abstain_precision": float(1 - yt[pt < cal.threshold].mean())
            if (pt < cal.threshold).any()
            else float("nan"),
        }
    )
    targets = {}
    for t in (0.6, 0.7, 0.8, 0.9):
        thr = C.threshold_for_precision(pv, yv, t)
        targets[f"{int(t * 100)}%"] = C.precision_coverage(pt, yt, kt, thr)
    return {
        "calibrator": cal.to_dict(),
        "test": test_report,
        "ece_test": ece,
        "reliability_test": reliability,
        "targets_on_test": targets,
    }


def run(model_name: str, with_latency: bool = True, target_precision: float = 0.8) -> dict:
    model_dir = ROOT / "models" / model_name
    index = Index.load(model_dir)
    rows = read_splits(SPLITS_CSV)
    vectors = np.load(model_dir / "embeddings.npy")
    row_of = {int(pid): i for i, pid in enumerate(np.load(model_dir / "photo_ids.npy"))}
    places = {}
    for p in read_jsonl(PROCESSED_DIR / "places_merged.jsonl"):
        places[p["wikidata_qid"] or f"{p['name'].lower()}@{p['lat']:.4f},{p['lon']:.4f}"] = p

    val = score(index, _queries_from_splits(rows, vectors, row_of, "val"), places)
    correct = [s for s, c in zip(val["_known_scores"], val["_known_correct"], strict=True) if c]
    reject = val["_unknown_scores"] + [
        s for s, c in zip(val["_known_scores"], val["_known_correct"], strict=True) if not c
    ]
    threshold = M.pick_threshold(correct, reject)

    test_site = score(index, _queries_from_splits(rows, vectors, row_of, "test"), places)
    film_look = score(index, _film_look_queries(rows, model_name), places)
    film = score(index, _film_queries(model_name), places)

    abstain = M.abstain_report(
        test_site["_known_scores"],
        test_site["_known_correct"],
        test_site["_unknown_scores"],
        threshold,
    )
    abstain["auroc_known_vs_unknown"] = M.auroc(
        test_site["_known_scores"], test_site["_unknown_scores"]
    )
    calibration = calibrate_on_val(val, test_site, target_precision)
    result = {
        "model": model_name,
        "index_version": index.manifest.get("version"),
        "places_indexed": index.n_places,
        "photos_indexed": index.size,
        "test_site": {k: v for k, v in test_site.items() if not k.startswith("_")},
        "test_film_look": {k: v for k, v in film_look.items() if not k.startswith("_")},
        "test_film": {k: v for k, v in film.items() if not k.startswith("_")},
        "val_threshold": threshold,
        "abstain_raw": abstain,  # one threshold on raw similarity (before milestone 18)
        "abstain": calibration["test"],  # calibrated probability (milestone 18)
        "calibration": calibration,
    }
    if with_latency:
        test_paths = [ROOT / r.path for r in rows if r.split == "test" and r.role == "query"]
        result["latency"] = measure_latency(index, model_name, test_paths)
    return result


def to_markdown(r: dict) -> str:
    def f(x, pct=True):
        if x is None or (isinstance(x, float) and np.isnan(x)):
            return "-"
        return f"{100 * x:.1f}%" if pct else f"{x:.1f}"

    s, fl, fm = r["test_site"], r.get("test_film_look", {}), r["test_film"]
    a, lat = r["abstain"], r.get("latency", {})
    cols = [s, fl, fm]

    def cell(c, key, pct):
        val = f(c.get(key), pct)
        ci = c.get(f"{key}_ci95")
        return f"{val} ({100 * ci[0]:.0f} to {100 * ci[1]:.0f})" if ci and val != "-" else val

    def row(label, key, pct=True):
        return f"| {label} | " + " | ".join(cell(c, key, pct) for c in cols) + " |"

    lines = [
        f"## {r['model']} · index {r['index_version']}",
        "",
        f"{r['places_indexed']} places, {r['photos_indexed']} reference photos indexed. "
        f"Test: {s.get('n_known', 0)} site photos of held-out places "
        f"(plus the same photos with a simulated film look), "
        f"{s.get('n_unknown', 0)} photos of places not in the database, "
        f"{fm.get('n', 0)} real film frames.",
        "",
        "| Metric | Site photos | Simulated film look | Real film frames |",
        "|---|---|---|---|",
        row("Recall@1", "recall@1"),
        row("Recall@5", "recall@5"),
        row("mAP@5", "map@5"),
        row("Median distance error (km)", "median_km_error", pct=False),
        "",
        "Brackets: 95% confidence interval (bootstrap over test photos).",
        "",
        "| City | Test photos | Recall@1 · site |",
        "|---|---|---|",
        *[
            f"| {c} | {v['n']} | {f(v['recall@1'])} |"
            for c, v in s.get("recall@1_by_city", {}).items()
        ],
        "",
        f"**Not a known spot** (threshold {a['threshold']:.3f}, chosen on val"
        + (
            f", calibrated for {100 * r['calibration']['calibrator']['target_precision']:.0f}% "
            "right answers"
            if r.get("calibration")
            else ""
        )
        + "):",
        f"abstain precision {f(a['abstain_precision'])}, "
        f"unknown places caught {f(a['unknown_caught'])}, "
        f"wrong-but-confident {f(a['wrong_but_confident'])}, "
        f"known photos answered {f(a['known_answered'])}, "
        f"AUROC {a['auroc_known_vs_unknown']:.3f}.",
    ]
    if r.get("calibration"):
        cal = r["calibration"]
        lines += [
            "",
            f"Calibration error on test (ECE): {cal['ece_test']:.3f}. "
            "Precision target chosen on val, checked on test:",
            "",
            "| Target | Right answers (test) | Known photos answered | Unknown caught |",
            "|---|---|---|---|",
            *[
                f"| {t} | {f(v['precision'])} | {f(v['known_answered'])} "
                f"| {f(v['unknown_caught'])} |"
                for t, v in cal["targets_on_test"].items()
            ],
        ]
    if lat:
        lines += [
            "",
            f"**Latency** (load + embed + search, one photo at a time, CPU): "
            f"p50 {lat['latency_p50_ms']:.0f} ms, p95 {lat['latency_p95_ms']:.0f} ms.",
        ]
    return "\n".join(lines) + "\n"


def log_to_mlflow(r: dict, run_name: str) -> None:
    uri = os.environ.get("MLFLOW_TRACKING_URI")
    if not uri:
        log.info("MLFLOW_TRACKING_URI not set: results saved to evals/results/ only")
        return
    try:
        import mlflow
    except ImportError:
        log.info("mlflow not installed, skipping")
        return
    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment("shotspot-recognition")
    flat = {}
    for group in ("test_site", "test_film_look", "test_film", "abstain", "abstain_raw", "latency"):
        for k, v in (r.get(group) or {}).items():
            if isinstance(v, int | float) and not (isinstance(v, float) and np.isnan(v)):
                flat[f"{group}.{k.replace('@', '_at_')}"] = float(v)
    with mlflow.start_run(run_name=run_name):
        mlflow.log_params(
            {
                "model": r["model"],
                "index_version": r["index_version"],
                "places_indexed": r["places_indexed"],
                "photos_indexed": r["photos_indexed"],
            }
        )
        mlflow.log_metrics(flat)
        mlflow.log_dict(r, "result.json")


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--model", default="dinov2-small")
    parser.add_argument("--no-latency", action="store_true")
    parser.add_argument("--no-mlflow", action="store_true")
    parser.add_argument(
        "--target-precision",
        type=float,
        default=0.8,
        help="share of answers that should be right (calibrated on val)",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")  # DagsHub MLflow settings
    write_labels(read_splits(SPLITS_CSV))
    result = run(
        args.model, with_latency=not args.no_latency, target_precision=args.target_precision
    )
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / f"{args.model}.json").write_text(
        json.dumps(result, indent=2, default=float) + "\n"
    )
    md = to_markdown(result)
    (RESULTS_DIR / f"{args.model}.md").write_text(md)
    if not args.no_mlflow:
        log_to_mlflow(result, run_name=f"baseline-{args.model}")
    print(md)


if __name__ == "__main__":
    main()
