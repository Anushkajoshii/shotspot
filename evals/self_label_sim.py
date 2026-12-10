"""Does the self-labelling loop help, and can it poison the index? (ADR-023)

Real visitor photos are still few, so the loop is measured on the frozen
Mumbai test set (v1.2), whose labels keypoints and other photographers
confirmed. Test photos are split BY PHOTOGRAPHER into:

  visitors   photos "uploaded" to the loop: the model answers from the split
             gallery, and each photo is labelled and gated by
             ml/self_label.label, exactly as live
  held out   photos never shown to the loop: they score the gallery before
             and after, so a gain can't be a photo finding itself

No photographer is on both sides, and a visitor photo that is a
near-duplicate of a held-out one is never added.

Scenarios (who labels the photo):

  naive      the model's top answer, added with no checks: plain
             self-training, the baseline the gates must beat
  model      the model's top answer, through the gates (no visitor input)
  thumbs     right answers confirmed, wrong ones get no label, gates
  hints      as thumbs, and a wrong answer's visitor names the real spot

--thin N cuts every spot's gallery to N photos first (a stable pick), so
every spot is a thin spot: the case the loop is for, since the frozen test
set's held-out photos are mostly of spots with 10+ photos.

The model never abstains here (live it would below its threshold), which
gives the gates more wrong labels to catch than live traffic would.

    uv run --group ml python -m evals.self_label_sim
"""

from __future__ import annotations

import argparse
import json
import logging
from collections import Counter
from pathlib import Path

import numpy as np

from evals.metrics import bootstrap_ci
from evals.mumbai_eval import RESULTS, bucket, model_vectors, spot_ranking
from evals.mumbai_labels import MODEL, MUMBAI, ROOT, WORK, read_jsonl
from ml.self_label import Partners, label, summary

FROZEN = ROOT / "evals" / "testset" / "mumbai-v1.2.json"
VISITOR_SHARE = 0.5
SCENARIOS = ("naive", "model", "thumbs", "hints")
BANDS = (("<5", 0, 5), ("5-9", 5, 10), ("10+", 10, 10**9))

log = logging.getLogger("self_label_sim")


class MemoVerifier:
    """One keypoint check per photo pair across all scenarios."""

    def __init__(self, verifier):
        self.v = verifier
        self.feats: dict[Path, object] = {}
        self.pairs: dict[tuple[Path, Path], int] = {}

    def features(self, path: Path, cache: bool = True):
        if path not in self.feats:
            self.feats[path] = self.v.features(path, cache=cache)
        return path

    def inliers(self, a: Path, b: Path) -> int:
        if (a, b) not in self.pairs:
            self.pairs[(a, b)] = self.v.inliers(self.feats[a], self.feats[b])
        return self.pairs[(a, b)]


def rows_for(scenario: str, visitors: list[dict], names: dict[str, str]) -> list[dict]:
    """What the upload log would hold for each visitor photo."""
    out = []
    for q in visitors:
        right = q["answer"] == q["truth"]
        row = {"id": q["id"], "top1_place_key": q["answer"], "abstained": False, "feedback": None}
        if scenario in ("thumbs", "hints"):
            row["feedback"] = right
            if not right and scenario == "hints":
                row["place_hint"] = names.get(q["truth"])
        out.append(row)
    return out


def held_out_recall(held, vecs, g, gkeys, counts) -> tuple[list[bool], dict]:
    hits = [spot_ranking(vecs[q["i"]], g, gkeys)[0][0] == q["truth"] for q in held]
    bands = {}
    for band, lo, hi in BANDS:
        sel = [h for q, h in zip(held, hits, strict=True) if lo <= counts[q["truth"]] < hi]
        bands[band] = f"{sum(sel)}/{len(sel)}"
    return hits, bands


def simulate(model: str = MODEL, frozen: Path = FROZEN, thin: int | None = None) -> dict:
    from ml.datasets import DHASH_NEAR_DUPLICATE_BITS, dhash
    from ml.rerank import KeypointVerifier

    fz = json.loads(frozen.read_text())
    refs = json.loads((WORK / "refs.json").read_text())
    scene = json.loads((WORK / "scene.json").read_text())
    at = {f"{r['ref_id']}@{r['place_key']}": i for i, r in enumerate(refs)}
    vecs = model_vectors(model, "refs", refs)
    author = {f"c{r['commons_id']}": r["author"] for r in read_jsonl(MUMBAI / "photos.jsonl")}
    names = {p["wikidata_qid"]: p["name"] for p in read_jsonl(MUMBAI / "places.jsonl")}

    gallery = [at[g] for g in fz["gallery"]]
    if thin:
        per: Counter[str] = Counter()
        cut = []
        for i in sorted(gallery, key=lambda i: bucket(refs[i]["ref_id"], "self-label-thin")):
            if per[refs[i]["place_key"]] < thin:
                per[refs[i]["place_key"]] += 1
                cut.append(i)
        gallery = cut
    g, gkeys = vecs[gallery], np.array([refs[i]["place_key"] for i in gallery])
    counts = Counter(gkeys.tolist())
    anchors = [i for i in gallery if refs[i]["ref_id"].startswith("c")]
    partners = Partners(
        place_keys=np.array([refs[i]["place_key"] for i in anchors]),
        vectors=vecs[anchors],
        paths=[ROOT / refs[i]["path"] for i in anchors],
    )

    queries = []
    for q in fz["queries"]:
        if q["split"] != "test" or q["kind"] != "photo" or q["truth"] is None:
            continue
        i = at[q["id"]]
        who = author.get(refs[i]["ref_id"]) or refs[i]["ref_id"]
        queries.append({"id": q["id"], "i": i, "truth": q["truth"], "author": who})
    visitors = [q for q in queries if bucket(q["author"], "self-label-visitor") < VISITOR_SHARE]
    held = [q for q in queries if bucket(q["author"], "self-label-visitor") >= VISITOR_SHARE]
    for q in visitors:
        q["answer"] = spot_ranking(vecs[q["i"]], g, gkeys)[0][0]
    log.info("%d visitor photos, %d held out", len(visitors), len(held))

    hashes: dict[Path, int] = {}

    def dhash_of(p: Path) -> int:
        if p not in hashes:
            hashes[p] = dhash(p)
        return hashes[p]

    held_hashes = [dhash_of(ROOT / refs[q["i"]]["path"]) for q in held]
    photo = {q["id"]: ROOT / refs[q["i"]]["path"] for q in visitors}
    qvec = {q["id"]: vecs[q["i"]] for q in visitors}
    place = {q["id"]: scene.get(refs[q["i"]]["path"], 0.0) for q in visitors}
    truth = {q["id"]: q["truth"] for q in visitors}
    catalog = set(counts) | set(truth.values())
    verifier = MemoVerifier(KeypointVerifier(device="cpu", cache_dir=WORK / "aliked"))

    before, before_bands = held_out_recall(held, vecs, g, gkeys, counts)
    out = {
        "model": model,
        "test_set": fz["version"],
        "gallery_photos": len(gallery),
        "thin": thin,
        "visitor_photos": len(visitors),
        "visitor_answers_right": sum(q["answer"] == q["truth"] for q in visitors),
        "held_out_photos": len(held),
        "held_out_spots": len({q["truth"] for q in held}),
        "before": {"recall@1": sum(before) / len(held), "by_gallery_size": before_bands},
        "scenarios": {},
    }
    for scenario in SCENARIOS:
        rows = rows_for(scenario, visitors, names)
        if scenario == "naive":
            added = [(r["id"], r["top1_place_key"]) for r in rows]
            s = {"accepted": len(added)}
        else:
            ds = label(rows, photo, names, catalog, qvec, place, partners, verifier,
                       dhash_of, DHASH_NEAR_DUPLICATE_BITS)  # fmt: skip
            added = [(d.upload_id, d.claimed) for d in ds if d.accepted]
            s = summary(ds)
        # Never a near-copy of a held-out photo: it would score itself.
        safe = [
            (u, k) for u, k in added
            if not any((dhash_of(photo[u]) ^ h).bit_count() <= DHASH_NEAR_DUPLICATE_BITS
                       for h in held_hashes)
        ]  # fmt: skip
        g2 = np.vstack([g, np.array([qvec[u] for u, _ in safe]).reshape(-1, g.shape[1])])
        k2 = np.concatenate([gkeys, np.array([k for _, k in safe], dtype=gkeys.dtype)])
        after, after_bands = held_out_recall(held, vecs, g2, k2, counts)
        wrong = [u for u, k in safe if truth[u] != k]
        out["scenarios"][scenario] = {
            **s,
            "added": len(safe),
            "wrong_labels_added": len(wrong),
            "label_precision": (len(safe) - len(wrong)) / len(safe) if safe else None,
            "spots_grown": len({k for _, k in safe}),
            "held_out_recall@1": sum(after) / len(held),
            "held_out_recall@1_ci95": bootstrap_ci([float(h) for h in after]),
            "by_gallery_size": after_bands,
            "held_out_fixed": sum(a and not b for a, b in zip(after, before, strict=True)),
            "held_out_broken": sum(b and not a for a, b in zip(after, before, strict=True)),
        }
        log.info("%s: %s", scenario, json.dumps(out["scenarios"][scenario]))
    out["keypoint_pairs_checked"] = len(verifier.pairs)
    return out


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--model", default=MODEL)
    p.add_argument("--frozen", type=Path, default=FROZEN)
    p.add_argument("--thin", type=int, help="cut every spot's gallery to this many photos")
    p.add_argument("--out", type=Path)
    a = p.parse_args(argv)
    r = simulate(a.model, a.frozen, a.thin)
    tag = f"-thin{a.thin}" if a.thin else ""
    path = a.out or RESULTS / f"self-label-sim-{a.model}-{r['test_set']}{tag}.json"
    path.write_text(json.dumps(r, indent=2) + "\n")
    print(json.dumps(r, indent=2))


if __name__ == "__main__":
    main()
