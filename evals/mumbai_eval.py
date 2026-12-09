"""The Mumbai test set and its baseline (ADR-022).

Only photos that show a place take part (CLIP scene filter), and a query
only counts when keypoints confirm it shows its spot (evals/mumbai_labels.py).

Queries
  photo      Commons photos, split BY PHOTOGRAPHER, verified against another
             photographer's photo of the same spot
  film_look  the same test photos with a film grade, letterbox and grain
             (evals/film_look.py): the film condition we can measure at scale
  street     Mapillary photos, split BY SEQUENCE, verified against Commons
             (GPS and heading alone rarely put the spot in frame)
  film       real film frames, eye-checked (still_labels.jsonl); very few,
             because TMDB backdrops are mostly promo close-ups
  unknown    verified photos of spots held out entirely (UNKNOWN_SHARE)

Gallery
  Train-split place photos of known spots, verified or not, as a live index
  would hold them. No photographer or sequence appears on both sides, and no
  query was in the data today's model was trained or chosen on.

The abstain threshold is picked on val and only reported on test.

    uv run --group ml python -m evals.mumbai_eval
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
from pathlib import Path

import numpy as np

from evals.metrics import abstain_report, auroc, bootstrap_ci, pick_threshold, recall_at_k
from evals.mumbai_labels import (
    MODEL,
    MUMBAI,
    ROOT,
    VERIFIED_INLIERS,
    WORK,
    is_place,
    read_jsonl,
)

LABELS = MUMBAI / "still_labels.jsonl"  # eye-checked film frames: still_id, place_key
FILM_LOOK = WORK / "film_look"
RESULTS = ROOT / "evals" / "results"
UNKNOWN_SHARE = 0.15
KINDS = ("photo", "film_look", "street", "film")

log = logging.getLogger("mumbai_eval")


def bucket(key: str, salt: str) -> float:
    """A stable number in [0, 1) for a key, so splits never move between runs."""
    return int(hashlib.sha1(f"{salt}:{key}".encode()).hexdigest()[:8], 16) / 2**32


def split_of(group: str) -> str:
    """40% test, 10% val, 50% train, by photographer, film or Mapillary sequence."""
    b = bucket(group, "mumbai-split")
    return "test" if b < 0.4 else "val" if b < 0.5 else "train"


def seen_before() -> set[str]:
    """Commons photos in the earlier dataset (data/processed/splits.csv). Today's
    model trained on its train split and was chosen on its val split, so none
    of them may be a query here."""
    import csv

    path = ROOT / "data" / "processed" / "splits.csv"
    if not path.exists():
        return set()
    with path.open() as f:
        return {f"c{r['photo_id']}" for r in csv.DictReader(f)}


def is_unknown_spot(place_key: str) -> bool:
    return bucket(place_key, "mumbai-unknown") < UNKNOWN_SHARE


def spot_ranking(
    query: np.ndarray, gallery: np.ndarray, keys: np.ndarray
) -> list[tuple[str, float]]:
    """Spots ordered by their best-matching gallery photo."""
    sims = gallery @ query
    best: dict[str, float] = {}
    for j in np.argsort(-sims):
        k = str(keys[j])
        if k not in best:
            best[k] = float(sims[j])
    return list(best.items())


def verified(name: str) -> set[str]:
    path = WORK / name
    rows = read_jsonl(path) if path.exists() else []
    return {r["ref_id"] for r in rows if r["inliers"] >= VERIFIED_INLIERS}


def build() -> dict:
    """Gallery and queries, as (split, kind, truth or None, source, index)."""
    refs = json.loads((WORK / "refs.json").read_text())
    stills = json.loads((WORK / "stills.json").read_text())
    scene = json.loads((WORK / "scene.json").read_text())
    ok = verified("commons_checks.jsonl") | verified("street_checks.jsonl")
    seen = seen_before()
    group = {f"c{r['commons_id']}": r["author"] or "" for r in read_jsonl(MUMBAI / "photos.jsonl")}
    group |= {f"m{r['photo_id']}": r["sequence"] for r in read_jsonl(MUMBAI / "mapillary.jsonl")}
    gallery, queries = [], []
    for i, r in enumerate(refs):
        if not is_place(scene, r["path"]):
            continue
        split = split_of(group.get(r["ref_id"]) or r["ref_id"])
        kind = "street" if r["ref_id"].startswith("m") else "photo"
        if split != "train" and r["ref_id"] in seen:
            continue  # the model already saw it: neither query nor gallery
        if is_unknown_spot(r["place_key"]):
            if split != "train" and r["ref_id"] in ok:
                queries.append((split, "unknown", None, "refs", i))
        elif split == "train":
            if kind == "photo" or r["ref_id"] in ok:
                gallery.append(i)
        elif r["ref_id"] in ok:
            queries.append((split, kind, r["place_key"], "refs", i))
            if kind == "photo":
                queries.append((split, "film_look", r["place_key"], "film_look", i))
    row_of = {s["still_id"]: i for i, s in enumerate(stills)}
    for lab in read_jsonl(LABELS) if LABELS.exists() else []:
        if is_unknown_spot(lab["place_key"]):
            continue
        i = row_of[lab["still_id"]]
        split = split_of(stills[i]["production_qid"])
        if split != "train":
            queries.append((split, "film", lab["place_key"], "stills", i))
    return {"gallery": gallery, "queries": queries}


def film_look_vectors(refs: list[dict], idx: list[int]) -> dict[int, np.ndarray]:
    """Embed film-look copies of the given photos (made once, cached)."""
    from PIL import Image, ImageOps

    from evals.film_look import apply_film_look, look_for
    from ml.embedders import load_embedder

    cache = WORK / f"film_look_{MODEL}.npz"
    have = dict(np.load(cache)) if cache.exists() else {}
    todo = [i for i in idx if refs[i]["ref_id"] not in have]
    if todo:
        FILM_LOOK.mkdir(parents=True, exist_ok=True)
        paths = []
        for i in todo:
            out = FILM_LOOK / f"{refs[i]['ref_id']}.jpg"
            if not out.exists():
                with Image.open(ROOT / refs[i]["path"]) as im:
                    img = ImageOps.exif_transpose(im).convert("RGB")
                rid = refs[i]["ref_id"]
                apply_film_look(img, look_for(rid), seed=int(bucket(rid, "grain") * 1e6)).save(
                    out, quality=90
                )
            paths.append(out)
        vecs = load_embedder(MODEL).embed_paths(paths)
        have |= {refs[i]["ref_id"]: v for i, v in zip(todo, vecs, strict=True)}
        np.savez(cache, **have)
    return {i: have[refs[i]["ref_id"]] for i in idx}


def evaluate() -> dict:
    refs = json.loads((WORK / "refs.json").read_text())
    data = build()
    vecs = {"refs": np.load(WORK / "refs.npy"), "stills": np.load(WORK / "stills.npy")}
    fl = film_look_vectors(refs, [i for _, k, _, _, i in data["queries"] if k == "film_look"])
    g = vecs["refs"][data["gallery"]]
    gkeys = np.array([refs[i]["place_key"] for i in data["gallery"]])
    scored = []
    for split, kind, truth, src, i in data["queries"]:
        v = fl[i] if src == "film_look" else vecs[src][i]
        ranking = spot_ranking(v, g, gkeys)
        scored.append(
            {
                "split": split,
                "kind": kind,
                "truth": truth,
                "ranked": [k for k, _ in ranking[:10]],
                "score": ranking[0][1],
            }
        )

    def known(split, kind=None):
        return [
            q
            for q in scored
            if q["split"] == split and q["truth"] and (kind is None or q["kind"] == kind)
        ]

    def unknown(split):
        return [q["score"] for q in scored if q["split"] == split and q["kind"] == "unknown"]

    val = known("val")
    t = pick_threshold(
        [q["score"] for q in val if q["ranked"][0] == q["truth"]],
        [q["score"] for q in val if q["ranked"][0] != q["truth"]] + unknown("val"),
    )
    out = {
        "model": MODEL,
        "gallery_photos": len(data["gallery"]),
        "gallery_spots": len(set(gkeys)),
        "threshold_from_val": t,
        "test": {},
    }
    for kind in KINDS:
        qs = known("test", kind)
        hits = [float(q["ranked"][0] == q["truth"]) for q in qs]
        out["test"][kind] = {
            "queries": len(qs),
            "spots": len({q["truth"] for q in qs}),
            "recall@1": recall_at_k([q["truth"] for q in qs], [q["ranked"] for q in qs], 1),
            "recall@5": recall_at_k([q["truth"] for q in qs], [q["ranked"] for q in qs], 5),
            "recall@1_ci95": bootstrap_ci(hits),
        }
    test_known = known("test")
    out["test"]["unknown_queries"] = len(unknown("test"))
    out["test"]["abstain"] = abstain_report(
        [q["score"] for q in test_known],
        [q["ranked"][0] == q["truth"] for q in test_known],
        unknown("test"),
        t,
    )
    out["test"]["auroc_known_vs_unknown"] = auroc([q["score"] for q in test_known], unknown("test"))
    return out


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--out", type=Path, default=RESULTS / f"mumbai-{MODEL}.json")
    a = p.parse_args(argv)
    r = evaluate()
    a.out.write_text(json.dumps(r, indent=2))
    print(json.dumps(r, indent=2))


if __name__ == "__main__":
    main()
