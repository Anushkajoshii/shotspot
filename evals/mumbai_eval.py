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

At most MAX_PER_GROUP queries per photographer (or sequence) per spot, so one
burst of near-identical shots can't dominate a spot's score. Besides strict
Recall@1, "within 300 m" also accepts a neighbour seen in the same view
(Oval Maidan with the High Court behind it).

Gallery
  Train-split place photos of known spots, verified or not, as a live index
  would hold them. No photographer or sequence appears on both sides, and no
  query was in the data today's model was trained or chosen on.

The abstain threshold is picked on val and only reported on test.

    uv run --group ml python -m evals.mumbai_eval [--model NAME]
    uv run --group ml python -m evals.mumbai_eval --write-training-splits SPLITS_CSV
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
from collections import Counter
from pathlib import Path

import numpy as np

from evals.metrics import (
    abstain_report,
    auroc,
    bootstrap_ci,
    haversine_km,
    pick_threshold,
    recall_at_k,
)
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
# One photographer's burst of near-identical shots once made up 27 of 28 test
# photos of a spot, so one hard photo counted 27 times. Cap it.
MAX_PER_GROUP = 3
NEAR_KM = 0.3  # "right within 300 m": a neighbour that is in the same view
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


def cap_per_group(cands: list[tuple], group_of, limit: int = MAX_PER_GROUP) -> list[tuple]:
    """Keep at most `limit` queries per (photographer or sequence, spot), picked
    by a stable hash so the choice never moves between runs."""
    kept, seen = [], Counter()
    for q in sorted(cands, key=lambda q: bucket(q[-1], "cap")):
        key = (group_of(q[-1]), q[2] or "?", q[0])
        if seen[key] < limit:
            seen[key] += 1
            kept.append(q)
    return kept


def build() -> dict:
    """Gallery and queries, as (split, kind, truth or None, source, index)."""
    refs = json.loads((WORK / "refs.json").read_text())
    stills = json.loads((WORK / "stills.json").read_text())
    scene = json.loads((WORK / "scene.json").read_text())
    ok = verified("commons_checks.jsonl") | verified("street_checks.jsonl")
    seen = seen_before()
    group = {f"c{r['commons_id']}": r["author"] or "" for r in read_jsonl(MUMBAI / "photos.jsonl")}
    group |= {f"m{r['photo_id']}": r["sequence"] for r in read_jsonl(MUMBAI / "mapillary.jsonl")}
    gallery, cands = [], []  # cands: (split, kind, truth, place, ref_id) before the cap
    for i, r in enumerate(refs):
        if not is_place(scene, r["path"]):
            continue
        split = split_of(group.get(r["ref_id"]) or r["ref_id"])
        kind = "street" if r["ref_id"].startswith("m") else "photo"
        if split != "train" and r["ref_id"] in seen:
            continue  # the model already saw it: neither query nor gallery
        if is_unknown_spot(r["place_key"]):
            if split != "train" and r["ref_id"] in ok:
                cands.append((split, "unknown", r["place_key"], i, r["ref_id"]))
        elif split == "train":
            if kind == "photo" or r["ref_id"] in ok:
                gallery.append(i)
        elif r["ref_id"] in ok:
            cands.append((split, kind, r["place_key"], i, r["ref_id"]))
    queries = []
    for split, kind, place, i, _ in cap_per_group(cands, lambda rid: group.get(rid) or rid):
        truth = None if kind == "unknown" else place
        queries.append((split, kind, truth, "refs", i))
        if kind == "photo":
            queries.append((split, "film_look", truth, "film_look", i))
    row_of = {s["still_id"]: i for i, s in enumerate(stills)}
    for lab in read_jsonl(LABELS) if LABELS.exists() else []:
        if is_unknown_spot(lab["place_key"]):
            continue
        i = row_of[lab["still_id"]]
        split = split_of(stills[i]["production_qid"])
        if split != "train":
            queries.append((split, "film", lab["place_key"], "stills", i))
    return {"gallery": gallery, "queries": queries}


def model_vectors(model: str, name: str, rows: list[dict]) -> np.ndarray:
    """Embeddings of refs or stills under `model`, cached per model."""
    if model == MODEL:
        return np.load(WORK / f"{name}.npy")  # made by evals.mumbai_labels embed
    from ml.embedders import load_embedder

    cache = WORK / "models" / model / f"{name}.npy"
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.save(cache, load_embedder(model).embed_paths([ROOT / r["path"] for r in rows]))
    return np.load(cache)


def write_training_splits(path: Path) -> None:
    """A splits CSV for ml.train: Mumbai train photos plus the earlier 9-city
    training photos as extra negatives, Mumbai val photos for choosing epochs.

    Earlier photos of Mumbai spots are dropped: the Mumbai set re-splits those
    spots by photographer, and an old copy could sit on the wrong side.
    """
    import csv

    from ml.datasets import read_splits

    refs = json.loads((WORK / "refs.json").read_text())
    data = build()
    mumbai_spots = {r["wikidata_qid"] for r in read_jsonl(MUMBAI / "places.jsonl")}
    rows = []
    for r in read_splits(ROOT / "data" / "processed" / "splits.csv"):
        if r.split == "train" and r.role == "train" and r.place_key not in mumbai_spots:
            rows.append((r.photo_id, r.place_key, "train", "train", r.path))
    for i in data["gallery"]:
        rows.append(
            (int(refs[i]["ref_id"][1:]), refs[i]["place_key"], "train", "train", refs[i]["path"])
        )
    for split, kind, truth, _src, i in data["queries"]:
        if split != "val":
            continue
        rid = int(refs[i]["ref_id"][1:])
        if kind in ("photo", "street"):
            rows.append((rid, truth, "val", "query", refs[i]["path"]))
        elif kind == "film_look":  # the copy made by film_look_vectors
            copy = (FILM_LOOK / f"{refs[i]['ref_id']}.jpg").relative_to(ROOT)
            rows.append((-rid, truth, "val", "query", str(copy)))
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["photo_id", "place_key", "split", "role", "path"])
        w.writerows(rows)
    focus = sorted({refs[i]["place_key"] for i in data["gallery"]})
    path.with_suffix(".focus.json").write_text(json.dumps(focus))
    log.info("%d rows (%d Mumbai train spots) written to %s", len(rows), len(focus), path)


def film_look_vectors(
    refs: list[dict], idx: list[int], model: str = MODEL
) -> dict[int, np.ndarray]:
    """Embed film-look copies of the given photos (made once, cached)."""
    from PIL import Image, ImageOps

    from evals.film_look import apply_film_look, look_for
    from ml.embedders import load_embedder

    cache = WORK / f"film_look_{model}.npz"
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
        vecs = load_embedder(model).embed_paths(paths)
        have |= {refs[i]["ref_id"]: v for i, v in zip(todo, vecs, strict=True)}
        np.savez(cache, **have)
    return {i: have[refs[i]["ref_id"]] for i in idx}


def evaluate(model: str = MODEL) -> dict:
    refs = json.loads((WORK / "refs.json").read_text())
    data = build()
    stills = json.loads((WORK / "stills.json").read_text())
    vecs = {
        "refs": model_vectors(model, "refs", refs),
        "stills": model_vectors(model, "stills", stills),
    }
    fl = film_look_vectors(
        refs, [i for _, k, _, _, i in data["queries"] if k == "film_look"], model
    )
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

    where = {p["wikidata_qid"]: (p["lat"], p["lon"]) for p in read_jsonl(MUMBAI / "places.jsonl")}

    def near(truth: str, answer: str) -> bool:
        if truth == answer:
            return True
        a, b = where.get(truth), where.get(answer)
        return bool(a and b and haversine_km(*a, *b) <= NEAR_KM)

    val = known("val")
    t = pick_threshold(
        [q["score"] for q in val if q["ranked"][0] == q["truth"]],
        [q["score"] for q in val if q["ranked"][0] != q["truth"]] + unknown("val"),
    )
    out = {
        "model": model,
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
            "recall@1_within_300m": (
                sum(near(q["truth"], q["ranked"][0]) for q in qs) / len(qs) if qs else float("nan")
            ),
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
    p.add_argument("--model", default=MODEL)
    p.add_argument("--out", type=Path)
    p.add_argument("--write-training-splits", type=Path, help="write a splits CSV for ml.train")
    a = p.parse_args(argv)
    if a.write_training_splits:
        write_training_splits(a.write_training_splits)
        return
    r = evaluate(a.model)
    a.out = a.out or RESULTS / f"mumbai-{a.model}.json"
    a.out.write_text(json.dumps(r, indent=2))
    print(json.dumps(r, indent=2))


if __name__ == "__main__":
    main()
