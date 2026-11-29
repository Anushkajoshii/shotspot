"""Evaluate keypoint re-ranking (ALIKED + LightGlue + MAGSAC) on top of a model.

1. For every val and test query, the model's embedding search proposes the
   top K places. Each candidate's best-matching reference photo is checked
   with keypoints; match and inlier counts are saved, so tuning is cheap.
2. On VAL only, choose the signal (LightGlue matches or RANSAC inliers) and
   its weight. A weight of 0 means "re-ranking doesn't help": allowed.
3. Apply that once to TEST and write results in the same format as
   run_eval.py, so it becomes a row in the ablation report.

Search here is exact NumPy cosine search (FAISS isn't loaded, because PyTorch
and FAISS can't share a process on macOS); HNSW returns nearly the same lists.

Run it:  uv run --group ml python -m evals.run_rerank --model dinov2-small-ft-film
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from collections.abc import Sequence

import numpy as np

from data_pipeline.config import PROCESSED_DIR, ROOT
from data_pipeline.io import read_jsonl
from evals import metrics as M
from evals.film_look import make_film_look_copy
from evals.run_eval import FILM_LOOK_DIR, RESULTS_DIR, to_markdown, unknown_half
from ml.datasets import SPLITS_CSV, read_splits
from ml.rerank import INLIER_CAP

log = logging.getLogger(__name__)
TOP_K = 5
WEIGHTS = (0.0, 0.02, 0.05, 0.1, 0.2, 0.3, 0.5)
SIGNALS = ("inliers", "matches")


def place_key_of(p: dict) -> str:
    return p["wikidata_qid"] or f"{p['name'].lower()}@{p['lat']:.4f},{p['lon']:.4f}"


def candidates(q: np.ndarray, gallery: np.ndarray, g_keys: np.ndarray, k: int):
    """Top-k places for one query: (place, best similarity, index of best photo)."""
    sims = gallery @ q
    out, seen = [], set()
    for j in np.argsort(-sims):
        if g_keys[j] in seen:
            continue
        seen.add(g_keys[j])
        out.append((str(g_keys[j]), float(sims[j]), int(j)))
        if len(out) == k:
            break
    return out


def collect(model: str, k: int, device: str, limit: int | None) -> dict:
    """Search + keypoint checks for every query; cached to JSON."""
    import torch

    from ml.embedders import load_embedder
    from ml.rerank import KeypointVerifier

    torch.set_num_threads(4)
    rows = read_splits(SPLITS_CSV)
    model_dir = ROOT / "models" / model
    vectors = np.load(model_dir / "embeddings.npy")
    row_of = {int(pid): i for i, pid in enumerate(np.load(model_dir / "photo_ids.npy"))}
    g_rows = [r for r in rows if r.role in ("train", "gallery")]
    gallery = vectors[[row_of[r.photo_id] for r in g_rows]]
    g_keys = np.array([r.place_key for r in g_rows])

    queries = []  # (set, kind, truth, image path, vector or None)
    for r in rows:
        if r.role != "query":
            continue
        if r.split in ("val", "test"):
            queries.append(
                (r.split, "site", r.place_key, ROOT / r.path, vectors[row_of[r.photo_id]])
            )
        elif r.split == "unknown":
            queries.append(
                (
                    unknown_half(r.place_key),
                    "unknown",
                    None,
                    ROOT / r.path,
                    vectors[row_of[r.photo_id]],
                )
            )
    film = [r for r in rows if r.split == "test" and r.role == "query"]
    film_paths = [
        make_film_look_copy(ROOT / r.path, FILM_LOOK_DIR / f"{r.photo_id}.jpg", str(r.photo_id))
        for r in film
    ]
    film_vecs = load_embedder(model, device=device).embed_paths(film_paths)
    queries += [
        ("test", "film_look", r.place_key, p, v)
        for r, p, v in zip(film, film_paths, film_vecs, strict=True)
    ]
    if limit:
        queries = queries[:limit]

    verifier = KeypointVerifier(device="cpu", cache_dir=PROCESSED_DIR / "aliked")
    # Resume from the last checkpoint, if a previous run stopped part-way.
    checkpoint = PROCESSED_DIR / f"rerank_{model}.partial.json"
    out = json.loads(checkpoint.read_text())["queries"] if checkpoint.exists() else []
    if out:
        log.info("Resuming after %d saved queries", len(out))
    t0, start = time.perf_counter(), len(out)
    for n, (split, kind, truth, path, vec) in enumerate(queries, 1):
        if n <= start:
            continue
        qf = verifier.features(path)
        cands = []
        for place, sim, j in candidates(vec, gallery, g_keys, k):
            rf = verifier.features(ROOT / g_rows[j].path)
            m, inl = verifier.match_counts(qf, rf)
            cands.append({"place": place, "sim": sim, "matches": m, "inliers": inl})
        out.append({"split": split, "kind": kind, "truth": truth, "cands": cands})
        if n % 100 == 0:
            checkpoint.write_text(json.dumps({"queries": out}))
            rate = (time.perf_counter() - t0) / max(1, n - start)
            log.info(
                "%d/%d queries (%.1fs each, ~%.0f min left)",
                n,
                len(queries),
                rate,
                rate * (len(queries) - n) / 60,
            )
    checkpoint.unlink(missing_ok=True)
    return {"model": model, "top_k": k, "queries": out}


def rank(cands: list[dict], signal: str, weight: float) -> list[tuple[str, float]]:
    scored = [
        (c["place"], c["sim"] + weight * min(c[signal], INLIER_CAP) / INLIER_CAP) for c in cands
    ]
    return sorted(scored, key=lambda x: -x[1])


def score_set(qs: list[dict], signal: str, weight: float, places: dict) -> dict:
    known = [q for q in qs if q["truth"]]
    unknown = [q for q in qs if not q["truth"]]
    ranked_known = [rank(q["cands"], signal, weight) for q in known]
    truths = [q["truth"] for q in known]
    rankings = [[p for p, _ in r] for r in ranked_known]
    hits1 = [float(t in r[:1]) for t, r in zip(truths, rankings, strict=True)]
    hits5 = [float(t in r[:5]) for t, r in zip(truths, rankings, strict=True)]
    by_city: dict[str, list[float]] = {}
    for q, h in zip(known, hits1, strict=True):
        by_city.setdefault(places.get(q["truth"], {}).get("city", "Unknown"), []).append(h)
    dist = []
    for q, r in zip(known, rankings, strict=True):
        t, p = places.get(q["truth"]), places.get(r[0]) if r else None
        if t and p:
            dist.append(M.haversine_km(t["lat"], t["lon"], p["lat"], p["lon"]))
    return {
        "n": len(qs),
        "n_known": len(known),
        "n_unknown": len(unknown),
        "n_places": len(set(truths)),
        "recall@1": M.recall_at_k(truths, rankings, 1),
        "recall@1_ci95": M.bootstrap_ci(hits1),
        "recall@5": M.recall_at_k(truths, rankings, 5),
        "recall@5_ci95": M.bootstrap_ci(hits5),
        "map@5": M.map_at_k(truths, rankings, 5),
        "median_km_error": M.median(dist),
        "recall@1_by_city": {
            c: {"n": len(v), "recall@1": sum(v) / len(v)} for c, v in sorted(by_city.items())
        },
        "_known_scores": [r[0][1] if r else 0.0 for r in ranked_known],
        "_known_correct": [
            bool(r) and r[0][0] == t for r, t in zip(ranked_known, truths, strict=True)
        ],
        "_unknown_scores": [rank(q["cands"], signal, weight)[0][1] for q in unknown],
    }


def evaluate(data: dict, places: dict) -> dict:
    qs = data["queries"]
    val = [q for q in qs if q["split"] == "val" and q["kind"] in ("site", "unknown")]
    test_site = [q for q in qs if q["split"] == "test" and q["kind"] in ("site", "unknown")]
    test_film = [q for q in qs if q["kind"] == "film_look"]

    tuning = []
    for signal in SIGNALS:
        for w in WEIGHTS:
            s = score_set(val, signal, w, places)
            tuning.append(
                {
                    "signal": signal,
                    "weight": w,
                    "val_recall@1": s["recall@1"],
                    "val_recall@5": s["recall@5"],
                }
            )
    best = max(tuning, key=lambda t: (t["val_recall@1"], -t["weight"]))
    signal, weight = best["signal"], best["weight"]

    v = score_set(val, signal, weight, places)
    correct = [s for s, c in zip(v["_known_scores"], v["_known_correct"], strict=True) if c]
    reject = v["_unknown_scores"] + [
        s for s, c in zip(v["_known_scores"], v["_known_correct"], strict=True) if not c
    ]
    threshold = M.pick_threshold(correct, reject)

    site = score_set(test_site, signal, weight, places)
    film = score_set(test_film, signal, weight, places)
    abstain = M.abstain_report(
        site["_known_scores"], site["_known_correct"], site["_unknown_scores"], threshold
    )
    abstain["auroc_known_vs_unknown"] = M.auroc(site["_known_scores"], site["_unknown_scores"])
    clean = lambda d: {k: v for k, v in d.items() if not k.startswith("_")}  # noqa: E731
    return {
        "model": f"{data['model']}-rerank",
        "index_version": f"{data['model']} + keypoint re-ranking",
        "places_indexed": None,
        "photos_indexed": None,
        "rerank": {
            "top_k": data["top_k"],
            "signal": signal,
            "weight": weight,
            "tuning_on_val": tuning,
        },
        "test_site": clean(site),
        "test_film_look": clean(film),
        "test_film": {"n": 0},
        "val_threshold": threshold,
        "abstain": abstain,
    }


def measure_latency(model: str, n: int = 20, k: int = TOP_K, threads: int = 2) -> dict:
    """Seconds per query on CPU with `threads` threads (like the 2-vCPU server):
    query keypoints + k matches, with reference keypoints computed on the fly
    or precomputed (stored in the bundle)."""
    import torch

    from ml.rerank import KeypointVerifier

    torch.set_num_threads(threads)
    rows = [r for r in read_splits(SPLITS_CSV) if r.role == "query" and r.split == "test"][:n]
    refs = [r for r in read_splits(SPLITS_CSV) if r.role == "gallery"][: n * k]
    v = KeypointVerifier(device="cpu")
    v.features(ROOT / rows[0].path)  # warm-up
    t_feat, t_match = [], []
    for i, r in enumerate(rows):
        t = time.perf_counter()
        qf = v.features(ROOT / r.path)
        t_feat.append(time.perf_counter() - t)
        for ref in refs[i * k : (i + 1) * k]:
            rf = v.features(ROOT / ref.path)
            t = time.perf_counter()
            v.match_counts(qf, rf)
            t_match.append(time.perf_counter() - t)
    feat, match = float(np.median(t_feat)), float(np.median(t_match))
    return {
        "threads": threads,
        "top_k": k,
        "features_ms": 1000 * feat,
        "match_ms": 1000 * match,
        "per_query_ms_refs_precomputed": 1000 * (feat + k * match),
        "per_query_ms_refs_on_the_fly": 1000 * ((k + 1) * feat + k * match),
    }


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--model", default="dinov2-small-ft-film")
    parser.add_argument("--top-k", type=int, default=TOP_K)
    parser.add_argument("--device", default="cpu", help="for embedding film-look copies")
    parser.add_argument("--limit", type=int, help="only the first N queries (for a quick try)")
    parser.add_argument("--reuse", action="store_true", help="reuse saved keypoint results")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    cache = PROCESSED_DIR / f"rerank_{args.model}.json"
    if args.reuse and cache.exists():
        data = json.loads(cache.read_text())
    else:
        data = collect(args.model, args.top_k, args.device, args.limit)
        cache.write_text(json.dumps(data))
    places = {place_key_of(p): p for p in read_jsonl(PROCESSED_DIR / "places_merged.jsonl")}
    result = evaluate(data, places)
    result["latency_rerank"] = measure_latency(args.model, k=args.top_k)
    name = f"{args.model}-rerank"
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / f"{name}.json").write_text(json.dumps(result, indent=2, default=float) + "\n")
    md = to_markdown(result)
    (RESULTS_DIR / f"{name}.md").write_text(md)
    print(md)
    print("Chosen on val:", result["rerank"]["signal"], "weight", result["rerank"]["weight"])
    print(
        "Latency:",
        {k: round(v) if isinstance(v, float) else v for k, v in result["latency_rerank"].items()},
    )


if __name__ == "__main__":
    main()
