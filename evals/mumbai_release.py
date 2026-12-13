"""The release evaluation for a Mumbai-only bundle (ADR-024).

ShotSpot knows Mumbai only, so a release is judged on Mumbai, against the
bundle's own index, the way a visitor meets it:

  known     the frozen Mumbai test set (evals/testset/mumbai-v1.3.json):
            Commons photos whose spot keypoints confirmed. Each is searched
            with every photo by its photographer, and every near-duplicate of
            it, left out of the index (leave one photographer out), so it
            behaves like a new visitor's photo of a known spot.
  unknown   Commons photos of places in other cities (Delhi, Jaipur, Los
            Angeles...) that ShotSpot no longer knows. The right answer for
            each is "not a known spot", never a wrong Mumbai spot.

Both are split into val and test. The calibrator (ml/calibrate.py) is fitted
on val, its threshold picked on val for TARGET_PRECISION right answers, and
everything is reported once on test. The calibration is then written into the
bundle's manifest (the API reads it from there) and the results to
evals/results/release-<version>.json, which `make promote` gates on.

    make release-eval BUNDLE=bundles/<version>
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import os
from collections import Counter
from pathlib import Path

import numpy as np

from evals import metrics as M
from evals.mumbai_eval import bucket, model_vectors
from evals.mumbai_labels import CITY, MUMBAI, ROOT, WORK, read_jsonl, street_rows
from ml import calibrate as C
from ml.index import PlaceHit

RESULTS = ROOT / "evals" / "results"
# Each city's frozen test set; Mumbai's keeps its version (ADR-035). A city
# re-frozen after more photos is named by SHOTSPOT_TESTSET (e.g. hyderabad-v1.1).
FROZEN = (
    ROOT
    / "evals"
    / "testset"
    / (
        "mumbai-v1.3.json"
        if CITY == "mumbai"
        else f"{os.environ.get('SHOTSPOT_TESTSET') or CITY + '-v1'}.json"
    )
)
TARGET_PRECISION = 0.9
UNKNOWN_PER_SPLIT = 400  # photos of other cities, per split
SPLITS = ("val", "test")

log = logging.getLogger("mumbai_release")


def ranked_hits(
    sims: np.ndarray, keys: np.ndarray, keep: np.ndarray, ids: list, k: int = C.K_PHOTOS
) -> list[PlaceHit]:
    """Index.search for one query, with some photos left out: places by their
    best photo among the top k, with votes (as the API ranks them)."""
    rows = np.flatnonzero(keep)
    top = rows[np.argsort(-sims[rows])[:k]]
    best: dict[str, PlaceHit] = {}
    for j in top:
        key = str(keys[j])
        if key in best:
            best[key].votes += 1
        else:
            best[key] = PlaceHit(key, float(sims[j]), ids[j])
    return sorted(best.values(), key=lambda h: -h.score)


def authors() -> dict[str, str]:
    """Index photo id (as text) -> who took it, for every source."""
    photos = read_jsonl(ROOT / "data" / "processed" / "photos.jsonl")
    out = {str(r["commons_id"]): r["author"] for r in photos}
    out |= {str(r["commons_id"]): r["author"] for r in read_jsonl(MUMBAI / "photos.jsonl")}
    out |= {f"m{r['photo_id']}": r["sequence"] for r in street_rows()}
    search = MUMBAI / "search.jsonl"
    out |= {r["ref_id"]: r["author"] for r in (read_jsonl(search) if search.exists() else [])}
    return out


def local_paths() -> dict[str, Path]:
    out: dict[str, Path] = {}
    for r in json.loads((WORK / "refs.json").read_text()):
        rid = r["ref_id"]
        out[rid[1:] if rid.startswith("c") else rid] = ROOT / r["path"]
    with (ROOT / "data/processed/splits.csv").open() as f:
        for r in csv.DictReader(f):
            out.setdefault(str(r["photo_id"]), ROOT / r["path"])
    return out


def known_queries(frozen: Path) -> list[dict]:
    fz = json.loads(frozen.read_text())
    return [
        q for q in fz["queries"]
        if q["split"] in SPLITS and q["kind"] == "photo" and q["truth"] is not None
    ]  # fmt: skip


def unknown_queries(model: str, mumbai_keys: set[str]) -> tuple[np.ndarray, list[str], list[str]]:
    """Other cities' photos: (vectors, split per photo, photo ids)."""
    model_dir = ROOT / "models" / model
    vecs = np.load(model_dir / "embeddings.npy")
    pid = [str(p) for p in np.load(model_dir / "photo_ids.npy").tolist()]
    row = {p: i for i, p in enumerate(pid)}
    with (ROOT / "data/processed/splits.csv").open() as f:
        others = [r for r in csv.DictReader(f)
                  if r["place_key"] not in mumbai_keys and r["photo_id"] in row]  # fmt: skip
    # One photo per place first, so no city or landmark dominates.
    others.sort(key=lambda r: (bucket(r["place_key"], "release-unknown"),
                               bucket(r["photo_id"], "release-unknown")))  # fmt: skip
    seen, picked = set(), []
    for r in others:
        if r["place_key"] not in seen:
            seen.add(r["place_key"])
            picked.append(r)
    take = picked[: 2 * UNKNOWN_PER_SPLIT]
    split = ["val" if bucket(r["place_key"], "release-split") < 0.5 else "test" for r in take]
    return vecs[[row[r["photo_id"]] for r in take]], split, [r["photo_id"] for r in take]


def evaluate(
    bundle: Path,
    model: str,
    frozen: Path = FROZEN,
    target: float = TARGET_PRECISION,
    calibration_from: Path | None = None,
):
    """Score a bundle on the frozen test set. The calibrator and threshold are
    fitted on val, or, with calibration_from, taken unchanged from another
    bundle of the same model (a wave-2 city borrows Mumbai's: its own val is
    too small to set a threshold, ADR-035)."""
    from ml.datasets import DHASH_NEAR_DUPLICATE_BITS, dhash
    from ml.index import Index

    index = Index.load(bundle)
    catalog = json.loads((bundle / "catalog.json").read_text())
    coords = {k: (float(v["lat"]), float(v["lon"])) for k, v in catalog.items()}
    V = index.faiss_index.reconstruct_n(0, index.size)
    keys = np.array(index.place_keys)
    ids = index.photo_ids
    who = authors()
    gauth = np.array([who.get(str(p), str(p)) for p in ids])
    paths = local_paths()
    hashes: dict[str, int | None] = {}

    def hash_of(p: str) -> int | None:
        if p not in hashes:
            hashes[p] = dhash(paths[p]) if p in paths and paths[p].exists() else None
        return hashes[p]

    refs = json.loads((WORK / "refs.json").read_text())
    at = {f"{r['ref_id']}@{r['place_key']}": i for i, r in enumerate(refs)}
    rv = model_vectors(model, "refs", refs)
    rows: dict[str, list] = {s: [] for s in SPLITS}  # (features, correct, known, top1, top5)
    cases: list[dict] = []  # test photos only, in the order of rows["test"]

    def case(photo: str, truth: str | None, hits: list[PlaceHit]) -> dict:
        top = [[h.place_key, round(h.score, 4), str(h.photo_id)] for h in hits[:3]]
        return {"photo": photo, "truth": truth, "top": top}

    missing = Counter()
    film_queue: list[tuple[int, np.ndarray, str]] = []  # test photos for the film look
    for q in known_queries(frozen):
        if q["truth"] not in catalog:
            missing[q["truth"]] += 1
            continue
        i = at[q["id"]]
        rid = refs[i]["ref_id"]
        pid = rid[1:] if rid.startswith("c") else rid
        keep = gauth != who.get(pid, pid)
        qh = dhash(ROOT / refs[i]["path"])
        for j in np.flatnonzero(keep & (keys == q["truth"])):
            h = hash_of(str(ids[j]))
            if h is not None and (h ^ qh).bit_count() <= DHASH_NEAR_DUPLICATE_BITS:
                keep[j] = False
        hits = ranked_hits(V @ rv[i], keys, keep, ids)
        ranked = [h.place_key for h in hits]
        rows[q["split"]].append((C.features(hits, coords=coords, same_site_km=C.SAME_SITE_KM),
                                 bool(ranked) and ranked[0] == q["truth"], True,
                                 q["truth"] in ranked[:1], q["truth"] in ranked[:5]))  # fmt: skip
        if q["split"] == "test":
            cases.append(case(pid, q["truth"], hits))
            film_queue.append((i, keep, q["truth"]))
    uv, usplit, uids = unknown_queries(model, set(catalog))
    everything = np.ones(len(ids), bool)
    for v, s, u in zip(uv, usplit, uids, strict=True):
        hits = ranked_hits(V @ v, keys, everything, ids)
        rows[s].append((C.features(hits, coords=coords, same_site_km=C.SAME_SITE_KM),
                        False, False, False, False))  # fmt: skip
        if s == "test":
            cases.append(case(u, None, hits))

    def arrays(s):
        x = np.stack([r[0] for r in rows[s]])
        y = np.array([r[1] for r in rows[s]])
        k = np.array([r[2] for r in rows[s]])
        return x, y, k

    xv, yv, kv = arrays("val")
    xt, yt, kt = arrays("test")
    if calibration_from is None:
        cal = C.fit(xv, yv)
        cal.same_site_km = C.SAME_SITE_KM
        cal.threshold = C.threshold_for_precision(cal.proba(xv), yv, target)
        cal.target_precision = target
    else:
        cal = borrowed_calibrator(calibration_from, model)
    pt = cal.proba(xt)
    report = C.precision_coverage(pt, yt, kt, cal.threshold)
    report["auroc_known_vs_unknown"] = M.auroc(list(pt[kt]), list(pt[~kt]))
    known_test = [r for r in rows["test"] if r[2]]
    h1 = [float(r[3]) for r in known_test]
    h5 = [float(r[4]) for r in known_test]
    ece, _ = C.expected_calibration_error(pt, yt)
    for c, prob in zip(cases, pt, strict=True):
        c["confidence"] = round(float(prob), 4)
        c["answered"] = bool(prob >= cal.threshold)
    return {
        "bundle": bundle.name,
        "model": model,
        "protocol": f"{CITY.capitalize()} test set {json.loads(frozen.read_text())['version']}, "
        "leave one photographer out, against the bundle index",
        "index_photos": index.size,
        "index_places": index.n_places,
        "test_site": {
            "n_known": len(known_test),
            "n_spots": len({c["truth"] for c in cases if c["truth"]}),
            "n_unknown": int((~kt).sum()),
            "recall@1": float(np.mean(h1)),
            "recall@1_ci95": M.bootstrap_ci(h1),
            "recall@5": float(np.mean(h5)),
            "recall@5_ci95": M.bootstrap_ci(h5),
        },
        "val": {"n_known": int(kv.sum()), "n_unknown": int((~kv).sum())},
        "abstain": report,
        "ece_test": ece,
        "targets_on_test": {
            f"{int(t * 100)}%": C.precision_coverage(
                pt, yt, kt, C.threshold_for_precision(cal.proba(xv), yv, t)
            )
            for t in (0.8, 0.9, 0.95)
        },
        "calibration": {
            "calibrator": cal.to_dict(),
            "fitted_on": calibration_from.name if calibration_from else "val",
        },
        "val_threshold": cal.threshold,
        "queries_of_spots_not_in_catalogue": sum(missing.values()),
        "conditions": {
            "photo": photo_condition(known_test, pt[kt] >= cal.threshold),
            "film_look": film_look_condition(model, refs, film_queue, V, keys, ids, coords, cal),
            "film_frames": film_frames_condition(model, catalog, V, keys, ids, coords, cal),
        },
        "cases": cases,
    }


def photo_condition(known_test: list, answered: np.ndarray) -> dict:
    """The test photos themselves, in the same shape as the other conditions."""
    from evals import film_frames

    return film_frames.summarise(
        [(bool(r[3]), bool(r[4]), bool(a)) for r, a in zip(known_test, answered, strict=True)]
    )


def condition(hits_and_truth: list[tuple[list[PlaceHit], str]], coords: dict, cal) -> dict:
    """Recall and calibrated answers for one kind of query (photos, film look, frames)."""
    from evals import film_frames

    rows = []
    for hits, truth in hits_and_truth:
        ranked = [h.place_key for h in hits]
        x = C.features(hits, coords=coords, same_site_km=C.SAME_SITE_KM)
        prob = float(cal.proba(np.array([x]))[0])
        right = bool(ranked) and ranked[0] == truth
        rows.append((right, truth in ranked[:5], prob >= cal.threshold))
    return film_frames.summarise(rows)


def film_look_condition(model, refs, queue, V, keys, ids, coords, cal) -> dict:
    """The same test photos with a fixed film grade, letterbox and grain
    (evals/film_look.py), each searched with the same photos left out."""
    from evals.mumbai_eval import film_look_vectors

    fl = film_look_vectors(refs, [i for i, _, _ in queue], model)
    return condition(
        [(ranked_hits(V @ fl[i], keys, keep, ids), truth) for i, keep, truth in queue], coords, cal
    )


def film_frames_condition(model, catalog, V, keys, ids, coords, cal) -> dict:
    """Real film frames from the private set (evals/film_frames.py), if this
    computer has it. Against the whole index: no photographer to leave out."""
    from evals import film_frames

    rows, _ = film_frames.load(catalog)
    if not rows:
        return {"n": 0}
    from ml.embedders import load_embedder

    vecs = load_embedder(model).embed_paths([r["path"] for r in rows])
    everything = np.ones(len(ids), bool)
    pairs = [
        (ranked_hits(V @ v, keys, everything, ids), r["place_key"])
        for v, r in zip(vecs, rows, strict=True)
    ]
    return condition(pairs, coords, cal)


# A wave-2 city joins the product only when its own test set says so
# (ADR-035). Fixed on 12 December, before either city was measured.
CITY_GATE = {
    "test_photos": 100,
    "test_spots": 30,
    "recall@1": 0.80,
    "right_answers": 0.90,
    "unknown_caught": 0.95,
    # Added 13 December after Chennai answered 4 of 72 at 100% right: a city
    # that hardly answers can't pass on precision alone. Stricter only.
    "known_answered": 0.50,
}


def city_gate(result: dict, gate: dict = CITY_GATE) -> list[str]:
    """What a city's release result misses of the gate (empty: it passes)."""
    s, a = result["test_site"], result["abstain"]
    got = {
        "test_photos": s["n_known"],
        "test_spots": s.get("n_spots", 0),
        "recall@1": s["recall@1"],
        "right_answers": a["precision"],
        "unknown_caught": a["unknown_caught"],
        "known_answered": a["known_answered"],
    }
    return [f"{k} {got[k]:.3g} < {v}" for k, v in gate.items() if got[k] < v]


def borrowed_calibrator(bundle: Path, model: str) -> C.Calibrator:
    """Another bundle's calibrator and threshold, as its manifest ships them."""
    manifest = json.loads((bundle / "manifest.json").read_text())
    if manifest["model"] != model:
        raise SystemExit(f"{bundle.name} is model {manifest['model']}, not {model}")
    return C.Calibrator.from_dict(manifest["calibration"])


def write_into_bundle(bundle: Path, result: dict) -> None:
    """The API reads its calibration and threshold from the manifest."""
    path = bundle / "manifest.json"
    manifest = json.loads(path.read_text())
    s, a = result["test_site"], result["abstain"]
    manifest.update(
        {
            "abstain_threshold": result["val_threshold"],
            "calibration": result["calibration"]["calibrator"],
            "eval": {
                "protocol": result["protocol"],
                "recall@1": s["recall@1"],
                "recall@5": s["recall@5"],
                "right_answers": a["precision"],
                "known_answered": a["known_answered"],
                "unknown_caught": a["unknown_caught"],
                "test_photos": s["n_known"],
            },
        }
    )
    path.write_text(json.dumps(manifest, indent=2) + "\n")


def prepare(model: str, frozen: Path = FROZEN) -> int:
    """Embed what the evaluation needs with torch, before faiss is loaded: on
    macOS the two clash over OpenMP in one process (OMP Error #15). Run as its
    own step for a model whose vectors aren't cached yet."""
    from evals.mumbai_eval import film_look_vectors

    refs = json.loads((WORK / "refs.json").read_text())
    model_vectors(model, "refs", refs)
    at = {f"{r['ref_id']}@{r['place_key']}": i for i, r in enumerate(refs)}
    photos = sorted({at[q["id"]] for q in known_queries(frozen) if q["id"] in at})
    film_look_vectors(refs, photos, model)
    return len(photos)


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--bundle", type=Path, required=True)
    p.add_argument("--target", type=float, default=TARGET_PRECISION)
    p.add_argument("--prepare", action="store_true", help="only embed (torch, no faiss), then stop")
    p.add_argument(
        "--calibration-from", type=Path, help="use this bundle's calibrator and threshold"
    )
    a = p.parse_args(argv)
    manifest = json.loads((a.bundle / "manifest.json").read_text())
    if a.prepare:
        print(f"{prepare(manifest['model'])} test photos ready for {manifest['model']}")
        return
    r = evaluate(a.bundle, manifest["model"], target=a.target, calibration_from=a.calibration_from)
    cases = r.pop("cases")
    (RESULTS / f"release-{manifest['version']}-cases.json").write_text(
        json.dumps(cases, indent=1) + "\n"
    )
    out = RESULTS / f"release-{manifest['version']}.json"
    out.write_text(json.dumps(r, indent=2) + "\n")
    write_into_bundle(a.bundle, r)
    print(json.dumps({k: r[k] for k in ("test_site", "abstain", "targets_on_test")}, indent=2))
    if CITY != "mumbai":
        misses = city_gate(r)
        print(f"{CITY} gate: " + ("PASS" if not misses else "FAIL: " + "; ".join(misses)))


if __name__ == "__main__":
    main()
