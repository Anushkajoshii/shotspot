"""Keypoint second opinion for close calls only (build plan M16, ADR-034).

When the top two places are within GAP in similarity, count keypoint inliers
(ALIKED + LightGlue + MAGSAC, ml/rerank.py) between the photo and each
place's best few index photos, and swap the two when the runner-up has
clearly more. Whether ShotSpot answers, and how sure it says it is, are left
alone, so "not a known spot" can't get weaker; only the named place can change.

The rule is chosen on a dev set and then measured once on the test set:
- dev: index photos of Mumbai spots that aren't test or val photos, each
  searched with its photographer's photos and near-duplicates left out (the
  test set's own rule);
- test: the frozen Mumbai test set's photo queries.

    uv run --group ml python -m evals.close_calls --bundle bundles/<version>

Two steps in two processes, because faiss and torch each bring their own
OpenMP and crash together on macOS: "collect" searches the index and saves the
close calls to build/close_calls/, "check" counts keypoints and scores.
"""

from __future__ import annotations

import argparse
import itertools
import json
import logging
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "evals" / "results"
WORK_DIR = ROOT / "build" / "close_calls"
ALIKED_CACHE = ROOT / "data" / "processed" / "mumbai" / "labels" / "aliked"
DEV_SIZE = 600
REFS_PER_PLACE = 3
MAX_GAP = 0.05  # inliers are counted for every close call up to this gap
GAPS = (0.01, 0.02, 0.03, 0.05)
MIN_INLIERS = {"aliked": (20, 30, 50), "sift": (10, 15, 20, 30, 50)}  # SIFT finds fewer
RATIOS = (1.5, 2.0, 3.0)

log = logging.getLogger("close_calls")


@dataclass
class Call:
    split: str
    photo: str
    truth: str
    first: str
    second: str
    gap: float
    inliers_first: int = 0
    inliers_second: int = 0
    qpath: str = ""
    n: int = -1  # position in the query list


@dataclass(frozen=True)
class Rule:
    gap: float
    min_inliers: int
    ratio: float

    def swaps(self, c: Call) -> bool:
        return (
            c.gap < self.gap
            and c.inliers_second >= self.min_inliers
            and c.inliers_second >= self.ratio * max(c.inliers_first, 1)
        )


def score(calls: list[Call], n: int, rule: Rule | None) -> dict:
    """Recall@1 over n queries with the rule applied (None = as today)."""
    right = fixed = broken = 0
    for c in calls:
        before = c.first == c.truth
        after = (c.second if rule and rule.swaps(c) else c.first) == c.truth
        right += after
        fixed += after and not before
        broken += before and not after
    return {"right": right, "fixed": fixed, "broken": broken, "n": n}


@dataclass
class Query:
    split: str  # "dev" or "test"
    photo: str
    truth: str
    vector: np.ndarray  # as the index embedded it
    path: Path
    keep: np.ndarray  # index rows it may be matched with


def queries(bundle: Path, model: str, frozen: Path | None = None, seed: int = 7):
    """The index, and every dev and test query with the rows it may match: never
    its own photographer's photos, never a near-duplicate of itself."""
    from evals.mumbai_eval import model_vectors
    from evals.mumbai_labels import WORK
    from evals.mumbai_release import FROZEN, authors, known_queries, local_paths
    from ml.datasets import DHASH_NEAR_DUPLICATE_BITS, dhash
    from ml.index import Index

    frozen = frozen or FROZEN

    index = Index.load(bundle)
    V = index.faiss_index.reconstruct_n(0, index.size)
    keys = np.array(index.place_keys)
    ids = [str(p) for p in index.photo_ids]
    who = authors()
    gauth = np.array([who.get(p, p) for p in ids])
    paths = local_paths()
    hashes: dict[str, int | None] = {}

    def hash_of(p: str) -> int | None:
        if p not in hashes:
            hashes[p] = dhash(paths[p]) if p in paths and paths[p].exists() else None
        return hashes[p]

    def keep_for(photo: str, truth: str, qpath: Path) -> np.ndarray:
        keep = gauth != who.get(photo, photo)
        qh = dhash(qpath)
        for j in np.flatnonzero(keep & (keys == truth)):
            h = hash_of(ids[j])
            if h is not None and (h ^ qh).bit_count() <= DHASH_NEAR_DUPLICATE_BITS:
                keep[j] = False
        return keep

    refs = json.loads((WORK / "refs.json").read_text())
    at = {f"{r['ref_id']}@{r['place_key']}": i for i, r in enumerate(refs)}
    rv = model_vectors(model, "refs", refs)

    found: list[tuple[str, str, str, np.ndarray, Path]] = []  # split, photo, truth, vec, path
    evaluated: set[str] = set()
    known_places = set(keys.tolist())
    for q in known_queries(frozen):
        i = at[q["id"]]
        rid = refs[i]["ref_id"]
        pid = rid[1:] if rid.startswith("c") else rid
        evaluated.add(pid)
        if q["split"] == "test" and q["truth"] in known_places:
            found.append(("test", pid, q["truth"], rv[i], ROOT / refs[i]["path"]))

    rng = np.random.default_rng(seed)
    pool = [j for j, p in enumerate(ids) if p not in evaluated and p in paths and paths[p].exists()]
    for j in rng.permutation(pool)[:DEV_SIZE]:
        found.append(("dev", ids[j], str(keys[j]), V[j], paths[ids[j]]))

    out = []
    id_array = np.array(ids)
    for split, photo, truth, vec, qpath in found:
        keep = keep_for(photo, truth, qpath)
        if split == "dev":
            keep &= id_array != photo
        out.append(Query(split, photo, truth, vec, qpath, keep))
    return V, keys, ids, paths, out


def collect(bundle: Path, model: str, frozen: Path | None, seed: int = 7):
    """Every query of dev and test, with the two best places when they're close."""
    from evals.mumbai_release import ranked_hits

    V, keys, ids, paths, qs = queries(bundle, model, frozen, seed)
    calls: list[Call] = []
    counts = {"dev": 0, "test": 0}
    best_refs: dict[str, list[str]] = {}
    for n, q in enumerate(qs):
        split, photo, truth, qpath, keep = q.split, q.photo, q.truth, q.path, q.keep
        sims = V @ q.vector
        hits = ranked_hits(sims, keys, keep, ids)
        counts[split] += 1
        if len(hits) < 2:
            if hits:
                calls.append(
                    Call(split, photo, truth, hits[0].place_key, "", 1.0, qpath=str(qpath), n=n)
                )
            continue
        gap = hits[0].score - hits[1].score
        calls.append(
            Call(
                split,
                photo,
                truth,
                hits[0].place_key,
                hits[1].place_key,
                gap,
                qpath=str(qpath),
                n=n,
            )
        )
        if gap < MAX_GAP:
            for h in hits[:2]:
                rows = np.flatnonzero(keep & (keys == h.place_key))
                top = rows[np.argsort(-sims[rows])[:REFS_PER_PLACE]]
                best_refs[f"{n}|{h.place_key}"] = [ids[j] for j in top]
    needed = {r for refs in best_refs.values() for r in refs}
    return calls, counts, best_refs, {r: str(paths[r]) for r in needed if r in paths}


def saved(bundle: Path) -> Path:
    return WORK_DIR / f"{bundle.name}.json"


def save_collected(bundle: Path, frozen: Path | None) -> None:
    model = json.loads((bundle / "manifest.json").read_text())["model"]
    calls, counts, best_refs, paths = collect(bundle, model, frozen)
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    data = {"calls": [asdict(c) for c in calls], "counts": counts,
            "best_refs": best_refs, "paths": paths}  # fmt: skip
    saved(bundle).write_text(json.dumps(data))
    log.info("%d queries collected", len(calls))


def count_inliers(calls, best_refs, paths, device: str, kind: str = "aliked") -> float:
    if kind == "sift":
        from ml.sift_verify import SiftVerifier

        verifier = SiftVerifier()
    else:
        from ml.rerank import KeypointVerifier

        verifier = KeypointVerifier(device=device, cache_dir=ALIKED_CACHE)
    close = [c for c in calls if c.second and c.gap < MAX_GAP]
    log.info("%d close calls to check", len(close))
    started = time.perf_counter()
    for k, c in enumerate(close):
        qf = verifier.features(Path(c.qpath))
        for place, attr in ((c.first, "inliers_first"), (c.second, "inliers_second")):
            refs = best_refs.get(f"{c.n}|{place}", [])
            best = max(
                (
                    verifier.inliers(qf, verifier.features(Path(paths[r])))
                    for r in refs
                    if r in paths
                ),
                default=0,
            )
            setattr(c, attr, best)
        if k % 25 == 0:
            log.info("%d/%d", k, len(close))
    return (time.perf_counter() - started) / max(len(close), 1)


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--bundle", type=Path, required=True)
    p.add_argument("--frozen", type=Path, help="default: the release test set")
    p.add_argument("--device", default="cpu")
    p.add_argument("--step", choices=["collect", "check"], help="default: both, in turn")
    p.add_argument("--verifier", choices=["aliked", "sift"], default="aliked")
    a = p.parse_args(argv)
    if a.step == "collect":
        save_collected(a.bundle, a.frozen)
        return
    if a.step is None and not saved(a.bundle).exists():
        cmd = [sys.executable, "-m", "evals.close_calls", "--bundle", str(a.bundle),
               "--step", "collect", *(["--frozen", str(a.frozen)] if a.frozen else [])]  # fmt: skip
        subprocess.run(cmd, check=True)
    data = json.loads(saved(a.bundle).read_text())
    calls = [Call(**c) for c in data["calls"]]
    counts, best_refs, paths = data["counts"], data["best_refs"], data["paths"]
    per_call = count_inliers(calls, best_refs, paths, a.device, a.verifier)
    dev = [c for c in calls if c.split == "dev"]
    test = [c for c in calls if c.split == "test"]

    # Choose on dev: most net fixes; ties go to the rule that changes least.
    sweep = []
    for g, m, r in itertools.product(GAPS, MIN_INLIERS[a.verifier], RATIOS):
        rule = Rule(g, m, r)
        s = score(dev, counts["dev"], rule)
        sweep.append((s["fixed"] - s["broken"], -s["fixed"], rule, s))
    sweep.sort(key=lambda t: (-t[0], -t[1], t[2].gap, -t[2].min_inliers, -t[2].ratio))
    rule = sweep[0][2]

    before, after = score(test, counts["test"], None), score(test, counts["test"], rule)
    close_share = np.mean([c.gap < rule.gap for c in test if c.second])
    out = {
        "bundle": a.bundle.name,
        "protocol": "rule chosen on dev (index photos, leave one photographer out), "
        "measured once on the frozen test set",
        "verifier": a.verifier,
        "rule": rule.__dict__,
        "dev": {"before": score(dev, counts["dev"], None), "after": sweep[0][3]},
        "dev_sweep_top5": [{"rule": t[2].__dict__, **t[3]} for t in sweep[:5]],
        "test": {
            "before_recall@1": before["right"] / before["n"],
            "after_recall@1": after["right"] / after["n"],
            **{k: after[k] for k in ("fixed", "broken", "n")},
        },
        "test_close_call_share": float(close_share),
        "seconds_per_close_call": per_call,
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"close-calls-{a.verifier}-{a.bundle.name}.json").write_text(
        json.dumps(out, indent=2) + "\n"
    )
    print(
        json.dumps({k: out[k] for k in ("rule", "dev", "test", "seconds_per_close_call")}, indent=2)
    )


if __name__ == "__main__":
    main()
