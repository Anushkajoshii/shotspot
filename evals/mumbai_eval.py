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
PHOTOS = MUMBAI / "photos.jsonl"  # whose photographer decides the split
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
    group = {f"c{r['commons_id']}": r["author"] or "" for r in read_jsonl(PHOTOS)}
    group |= {f"m{r['photo_id']}": r["sequence"] for r in read_jsonl(MUMBAI / "mapillary.jsonl")}
    # A photo filed under two spots (86 Commons files, and street photos near
    # two spots) has no single right answer: gallery yes, query never.
    spots_of = Counter(r["ref_id"] for r in refs)
    gallery, cands = [], []  # cands: (split, kind, truth, place, ref_id) before the cap
    for i, r in enumerate(refs):
        if r["ref_id"][0] in "so" or not is_place(scene, r["path"]):
            continue  # search hits never join test set v1.1 (see evaluate_frozen)
        split = split_of(group.get(r["ref_id"]) or r["ref_id"])
        kind = "street" if r["ref_id"].startswith("m") else "photo"
        if split != "train" and r["ref_id"] in seen:
            continue  # the model already saw it: neither query nor gallery
        if is_unknown_spot(r["place_key"]):
            if split != "train" and r["ref_id"] in ok and spots_of[r["ref_id"]] == 1:
                cands.append((split, "unknown", r["place_key"], i, r["ref_id"]))
        elif split == "train":
            if kind == "photo" or r["ref_id"] in ok:
                gallery.append(i)
        elif r["ref_id"] in ok and spots_of[r["ref_id"]] == 1:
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


def freeze(path: Path, version: str) -> dict:
    """Write today's test set as photo ids, so later data can't move it."""
    refs = json.loads((WORK / "refs.json").read_text())
    stills = json.loads((WORK / "stills.json").read_text())
    d = build()

    def ident(src: str, i: int) -> str:
        if src == "stills":
            return "t" + stills[i]["still_id"]
        return f"{refs[i]['ref_id']}@{refs[i]['place_key']}"

    frozen = {
        "version": version,
        "gallery": [ident("refs", i) for i in d["gallery"]],
        "queries": [
            {"split": s, "kind": k, "truth": t, "source": src, "id": ident(src, i)}
            for s, k, t, src, i in d["queries"]
        ],
    }
    path.write_text(json.dumps(frozen))
    return {"gallery": len(frozen["gallery"]), "queries": len(frozen["queries"])}


def evaluate_frozen(model: str, frozen: Path, grow: bool) -> dict:
    """Score the frozen test set (exact same queries), optionally with a grown
    gallery: every newer verified photo of a known spot, except photos by
    anyone who took a val or test query, and near-duplicates of a query.
    Comparing grow=False and grow=True measures what coverage alone buys."""
    from ml.datasets import DHASH_NEAR_DUPLICATE_BITS, dhash

    fz = json.loads(frozen.read_text())
    refs = json.loads((WORK / "refs.json").read_text())
    stills = json.loads((WORK / "stills.json").read_text())
    scene = json.loads((WORK / "scene.json").read_text())
    at = {f"{r['ref_id']}@{r['place_key']}": i for i, r in enumerate(refs)}
    at_still = {"t" + s["still_id"]: i for i, s in enumerate(stills)}
    vecs = {"refs": model_vectors(model, "refs", refs)}
    gallery = [at[g] for g in fz["gallery"] if g in at]
    missing = len(fz["gallery"]) - len(gallery)
    if missing:
        raise ValueError(f"{missing} frozen gallery photos are gone from refs.json")
    added = Counter()
    if grow:
        author = {f"c{r['commons_id']}": r["author"] for r in read_jsonl(MUMBAI / "photos.jsonl")}
        search = MUMBAI / "search.jsonl"
        author |= {
            r["ref_id"]: r["author"] for r in (read_jsonl(search) if search.exists() else [])
        }
        ok = verified("commons_checks.jsonl") | verified("search_checks.jsonl")
        query_ids = {q["id"].split("@")[0] for q in fz["queries"]}
        query_authors = {author.get(q) for q in query_ids} - {None}
        query_hashes = [dhash(ROOT / refs[at[q["id"]]]["path"])
                        for q in fz["queries"] if q["id"] in at]  # fmt: skip
        have = set(fz["gallery"])
        for i, r in enumerate(refs):
            rid = r["ref_id"]
            if (
                f"{rid}@{r['place_key']}" in have
                or rid in query_ids
                or rid not in ok
                or rid[0] == "m"
            ):
                continue
            if is_unknown_spot(r["place_key"]) or not is_place(scene, r["path"]):
                continue
            if author.get(rid) in query_authors:
                continue
            h = dhash(ROOT / r["path"])
            if any(bin(h ^ q).count("1") <= DHASH_NEAR_DUPLICATE_BITS for q in query_hashes):
                continue
            gallery.append(i)
            added[rid[0]] += 1
    g = vecs["refs"][gallery]
    gkeys = np.array([refs[i]["place_key"] for i in gallery])
    fl_idx = [at[q["id"]] for q in fz["queries"] if q["source"] == "film_look"]
    fl = film_look_vectors(refs, fl_idx, model)
    sv = (
        model_vectors(model, "stills", stills)
        if any(q["source"] == "stills" for q in fz["queries"])
        else None
    )
    counts = Counter(gkeys.tolist())
    out = {
        "model": model,
        "test_set": fz["version"],
        "grown": grow,
        "gallery_photos": len(gallery),
        "added": dict(added),
        "test": {},
    }
    rows = []
    for q in fz["queries"]:
        if q["split"] != "test" or q["truth"] is None:
            continue
        if q["source"] == "stills":
            v = sv[at_still[q["id"]]]
        elif q["source"] == "film_look":
            v = fl[at[q["id"]]]
        else:
            v = vecs["refs"][at[q["id"]]]
        top = spot_ranking(v, g, gkeys)[0][0]
        rows.append((q["kind"], q["truth"], top == q["truth"]))
    for kind in ("photo", "film_look", "street"):
        hits = [h for k, _, h in rows if k == kind]
        out["test"][kind] = {
            "queries": len(hits),
            "recall@1": sum(hits) / len(hits) if hits else float("nan"),
            "recall@1_ci95": bootstrap_ci([float(h) for h in hits]),
        }
    out["test"]["photo_by_gallery_size"] = {
        band: f"{sum(h for _, t, h in sel)}/{len(sel)}"
        for band, lo, hi in (("<5", 0, 5), ("5-9", 5, 10), ("10-19", 10, 20), ("20+", 20, 10**9))
        for sel in [[r for r in rows if r[0] == "photo" and lo <= counts[r[1]] < hi]]
    }
    return out


def evaluate_lopo(model: str, frozen: Path) -> dict:
    """Leave one photographer out: the production-like protocol.

    Live, the index holds every photo of a spot, not the 50% the split keeps,
    so the split gallery understates thin spots. Here each frozen test photo is
    searched against ALL verified-or-category place photos of known spots,
    minus its own photographer's photos and near-duplicates of it.
    """
    from ml.datasets import DHASH_NEAR_DUPLICATE_BITS, dhash

    fz = json.loads(frozen.read_text())
    refs = json.loads((WORK / "refs.json").read_text())
    scene = json.loads((WORK / "scene.json").read_text())
    at = {f"{r['ref_id']}@{r['place_key']}": i for i, r in enumerate(refs)}
    v = model_vectors(model, "refs", refs)
    author = {f"c{r['commons_id']}": r["author"] for r in read_jsonl(MUMBAI / "photos.jsonl")}
    author |= {f"m{r['photo_id']}": r["sequence"] for r in read_jsonl(MUMBAI / "mapillary.jsonl")}
    search = MUMBAI / "search.jsonl"
    author |= {r["ref_id"]: r["author"] for r in (read_jsonl(search) if search.exists() else [])}
    ok = verified("street_checks.jsonl") | verified("search_checks.jsonl")
    gallery = [
        i
        for i, r in enumerate(refs)
        if is_place(scene, r["path"])
        and not is_unknown_spot(r["place_key"])
        and (r["ref_id"][0] == "c" or r["ref_id"] in ok)
    ]
    g = v[gallery]
    gkeys = np.array([refs[i]["place_key"] for i in gallery])
    gauth = np.array([author.get(refs[i]["ref_id"]) or refs[i]["ref_id"] for i in gallery])
    ghash = np.array([dhash(ROOT / refs[i]["path"]) for i in gallery], dtype=np.uint64)
    rows = []
    for q in fz["queries"]:
        if q["split"] != "test" or q["kind"] != "photo":
            continue
        i = at[q["id"]]
        qa = author.get(refs[i]["ref_id"]) or refs[i]["ref_id"]
        qh = np.uint64(dhash(ROOT / refs[i]["path"]))
        near = np.array([bin(int(h ^ qh)).count("1") <= DHASH_NEAR_DUPLICATE_BITS for h in ghash])
        keep = (gauth != qa) & ~near
        others = keep & (gkeys == q["truth"])
        top = spot_ranking(v[i], g[keep], gkeys[keep])[0][0]
        rows.append((q["truth"], int(others.sum()), top == q["truth"]))
    out = {"model": model, "protocol": "leave one photographer out",
           "test_set": fz["version"], "gallery_photos": len(gallery), "queries": len(rows),
           "recall@1": sum(h for *_, h in rows) / len(rows),
           "recall@1_ci95": bootstrap_ci([float(h) for *_, h in rows])}  # fmt: skip
    out["by_photos_of_spot"] = {}
    for band, lo, hi in (("<5", 0, 5), ("5-9", 5, 10), ("10-19", 10, 20), ("20+", 20, 10**9)):
        sel = [h for _, n, h in rows if lo <= n < hi]
        out["by_photos_of_spot"][band] = f"{sum(sel)}/{len(sel)}"
    return out


INDEX_EXTRA = MUMBAI / "index_extra.npz"


def export_index_extra(path: Path = INDEX_EXTRA) -> dict:
    """The Mumbai photos the production index should hold (ml/bundle.py).

    The same photos as the leave-one-photographer-out gallery: Commons
    category photos that show a place, plus street and search photos that
    keypoints verified against another photographer's photo of the spot. A
    photo filed under two spots is left out (no single answer). Vectors are
    the live model's, so they sit in the same space as the rest of the index.
    """
    refs = json.loads((WORK / "refs.json").read_text())
    scene = json.loads((WORK / "scene.json").read_text())
    vecs = np.load(WORK / "refs.npy")
    ok = verified("street_checks.jsonl") | verified("search_checks.jsonl")
    spots_of = Counter(r["ref_id"] for r in refs)
    keep = [
        i
        for i, r in enumerate(refs)
        if spots_of[r["ref_id"]] == 1
        and is_place(scene, r["path"])
        and (r["ref_id"][0] == "c" or r["ref_id"] in ok)
    ]
    ids = [refs[i]["ref_id"] for i in keep]
    keys = [refs[i]["place_key"] for i in keep]
    np.savez(path, photo_ids=np.array(ids), place_keys=np.array(keys), vectors=vecs[keep])
    return {
        "photos": len(ids),
        "spots": len(set(keys)),
        "by_source": dict(Counter(i[0] for i in ids)),
    }


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--model", default=MODEL)
    p.add_argument("--out", type=Path)
    p.add_argument("--write-training-splits", type=Path, help="write a splits CSV for ml.train")
    p.add_argument("--frozen", type=Path, help="score a frozen test set (testset_v1_1.json)")
    p.add_argument("--grow", action="store_true", help="with --frozen: add newer verified photos")
    p.add_argument("--freeze", type=Path, help="write the current test set to this file")
    p.add_argument(
        "--export-index", action="store_true", help="write the Mumbai photos for the live index"
    )
    p.add_argument("--lopo", action="store_true", help="with --frozen: leave one photographer out")
    p.add_argument("--version", default="v1.2")
    p.add_argument("--photos", type=Path, help="photos.jsonl to split by (a snapshot)")
    a = p.parse_args(argv)
    global PHOTOS
    if a.photos:
        PHOTOS = a.photos
    if a.export_index:
        print(export_index_extra())
        return
    if a.freeze:
        print(freeze(a.freeze, a.version))
        return
    if a.frozen and a.lopo:
        r = evaluate_lopo(a.model, a.frozen)
        (a.out or RESULTS / f"mumbai-{a.model}-{r['test_set']}-lopo.json").write_text(
            json.dumps(r, indent=2) + "\n"
        )
        print(json.dumps(r, indent=2))
        return
    if a.frozen:
        r = evaluate_frozen(a.model, a.frozen, a.grow)
        tag = "grown" if a.grow else "frozen"
        (a.out or RESULTS / f"mumbai-{a.model}-{r['test_set']}-{tag}.json").write_text(
            json.dumps(r, indent=2) + "\n"
        )
        print(json.dumps(r, indent=2))
        return
    if a.write_training_splits:
        write_training_splits(a.write_training_splits)
        return
    r = evaluate(a.model)
    a.out = a.out or RESULTS / f"mumbai-{a.model}.json"
    a.out.write_text(json.dumps(r, indent=2))
    print(json.dumps(r, indent=2))


if __name__ == "__main__":
    main()
