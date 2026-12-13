"""Which Mumbai spot does each reference photo really show? Labels for the test set.

A Commons, Mapillary or search photo is filed under a spot, but may show a
neighbour or no place at all. Each one is checked with keypoints (ALIKED +
LightGlue + MAGSAC, see ml/rerank.py) against another photographer's photos
of the same spot; only verified photos become test queries. Keypoints don't
depend on the embedding model, so the labels aren't simply "what today's model
already gets right".

TMDB film stills were once labelled here too; they were removed (ADR-026):
TMDB's terms don't cover measuring or training on its images.

    uv run --group ml python -m evals.mumbai_labels embed
    uv run --group ml python -m evals.mumbai_labels verify-street
    uv run --group ml python -m evals.mumbai_labels verify-commons
    uv run --group ml python -m evals.mumbai_labels verify-search
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
# The city being labelled and measured (ADR-035). Mumbai unless a wave-2 city
# is named: SHOTSPOT_CITY=hyderabad uv run ... evals.mumbai_labels embed
CITY = os.environ.get("SHOTSPOT_CITY", "mumbai")
MUMBAI = ROOT / "data" / "processed" / CITY
WORK = MUMBAI / "labels"
MODEL = "dinov2-small-ft-people"
TOP_SPOTS = 10
REFS_PER_SPOT = 3
MIN_INLIERS = 30
MIN_PLACE = 0.5
# Eye checks on 70 candidates: chance matches reach ~45 inliers, real ones ~100.
VERIFIED_INLIERS = 50

log = logging.getLogger("mumbai_labels")


# Spots closer than this are twins (Bhagyalakshmi temple stands 33 m from
# Charminar, at its base): no photo can tell them apart, so a search hit filed
# under one may show the other and still pass keypoints (ADR-035).
TWIN_M = 50.0


def twin_spots(places: list[dict], metres: float = TWIN_M) -> set[str]:
    """Spots with another spot closer than `metres`."""
    import math

    pts = [
        (p["wikidata_qid"], math.radians(p["lat"]), math.radians(p["lon"]))
        for p in places
        if p.get("lat") is not None and p.get("lon") is not None
    ]
    out = set()
    for i, (a, la, lo) in enumerate(pts):
        for b, lb, lob in pts[i + 1 :]:
            d = 6_371_000 * math.hypot(lb - la, (lob - lo) * math.cos((la + lb) / 2))
            if d < metres:
                out |= {a, b}
    return out


def is_place(scene: dict[str, float], path: str | Path) -> bool:
    """CLIP says the photo shows a place, not people or a sign (evals/scene_filter.py)."""
    return scene.get(str(path), 0.0) >= MIN_PLACE


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def street_rows() -> list[dict]:
    """Mapillary street photos of the city's spots (a wave-2 city may have none yet)."""
    path = MUMBAI / "mapillary.jsonl"
    return read_jsonl(path) if path.exists() else []


def references() -> list[dict]:
    """Every reference photo with a spot: Commons, Mapillary, then search hits.

    Search hits ("s" Commons search, "o" Openverse) are only candidates until
    verify-search confirms them; the test-set builder leaves them out.
    """
    refs = [
        {"ref_id": f"c{r['commons_id']}", "place_key": r["place_key"], "path": r["local_path"]}
        for r in read_jsonl(MUMBAI / "photos.jsonl")
    ]
    refs += [
        {"ref_id": f"m{r['photo_id']}", "place_key": r["place_key"], "path": r["path"]}
        for r in street_rows()
    ]
    search = MUMBAI / "search.jsonl"
    refs += [
        {"ref_id": r["ref_id"], "place_key": r["place_key"], "path": r["local_path"]}
        for r in (read_jsonl(search) if search.exists() else [])
        if r.get("local_path")
    ]
    return [r for r in refs if (ROOT / r["path"]).exists()]


def top_spots(
    query: np.ndarray, refs: np.ndarray, keys: np.ndarray, n_spots: int, n_refs: int
) -> list[tuple[str, float, list[int]]]:
    """Best spots for one query: (spot, best similarity, indices of its best refs)."""
    sims = refs @ query
    order = np.argsort(-sims)
    out: dict[str, list[int]] = {}
    for j in order:
        key = str(keys[j])
        if key not in out:
            if len(out) == n_spots:
                continue
            out[key] = []
        if len(out[key]) < n_refs:
            out[key].append(int(j))
        if len(out) == n_spots and all(len(v) == n_refs for v in out.values()):
            break
    return [(k, float(sims[v[0]]), v) for k, v in out.items()]


def decide(cands: list[dict], min_inliers: int = MIN_INLIERS) -> dict | None:
    """The candidate label for a still, or None when nothing is verified.

    The spot with the most inliers wins. A clear runner-up (at least half the
    winner's inliers, and itself above the bar) means two spots look alike in
    this still, so no label is given rather than a coin flip.
    """
    ranked = sorted(cands, key=lambda c: -c["inliers"])
    if not ranked or ranked[0]["inliers"] < min_inliers:
        return None
    if len(ranked) > 1 and ranked[1]["inliers"] >= max(min_inliers, ranked[0]["inliers"] / 2):
        return None
    return ranked[0]


def embed() -> None:
    from ml.embedders import load_embedder

    WORK.mkdir(parents=True, exist_ok=True)
    refs = references()
    emb = load_embedder(MODEL)
    for name, rows in (("refs", refs),):
        t0 = time.perf_counter()
        vecs = emb.embed_paths([ROOT / r["path"] for r in rows])
        np.save(WORK / f"{name}.npy", vecs)
        (WORK / f"{name}.json").write_text(json.dumps(rows))
        log.info("%s: %d embedded in %.0fs", name, len(rows), time.perf_counter() - t0)


def canonical_photos() -> dict[str, str]:
    """One clear photo per spot to judge against: its Wikidata image when we
    downloaded it, else its first Commons photo."""
    image = {p["wikidata_qid"]: p.get("image") for p in read_jsonl(MUMBAI / "places.jsonl")}
    out: dict[str, str] = {}
    for r in read_jsonl(MUMBAI / "photos.jsonl"):
        key = r["place_key"]
        if r["file_name"] == image.get(key) or key not in out:
            out[key] = r["local_path"]
    return out


def verify_street() -> None:
    """Does a Mapillary photo really show its spot? GPS and heading only say the
    camera stood near it, facing it. Keypoints against the spot's most similar
    Commons photos decide."""
    import torch

    from ml.rerank import KeypointVerifier

    torch.set_num_threads(4)
    refs = json.loads((WORK / "refs.json").read_text())
    rvec = np.load(WORK / "refs.npy")
    scene = json.loads((WORK / "scene.json").read_text())
    commons = [
        i for i, r in enumerate(refs) if r["ref_id"].startswith("c") and is_place(scene, r["path"])
    ]
    by_spot: dict[str, list[int]] = {}
    for i in commons:
        by_spot.setdefault(refs[i]["place_key"], []).append(i)
    verifier = KeypointVerifier(device="cpu", cache_dir=WORK / "aliked")
    with (WORK / "street_checks.jsonl").open("w") as f:
        for i, r in enumerate(refs):
            if not r["ref_id"].startswith("m"):
                continue
            own = by_spot.get(r["place_key"], [])
            best = sorted(own, key=lambda j: -float(rvec[j] @ rvec[i]))[: REFS_PER_SPOT + 1]
            qf = verifier.features(ROOT / r["path"])
            inl = max(
                (verifier.inliers(qf, verifier.features(ROOT / refs[j]["path"])) for j in best),
                default=0,
            )
            f.write(
                json.dumps({"ref_id": r["ref_id"], "place_key": r["place_key"], "inliers": inl})
                + "\n"
            )
    log.info("street checks written")


def verify_commons() -> None:
    """Does a Commons photo filed under a spot really show it? Categories also
    hold museum objects, maps and nearby streets. A photo counts as verified
    when keypoints match it to a photo of the same spot by ANOTHER photographer
    (the cleaning used for Google Landmarks v2 "clean"). Photographers matter:
    one person's burst of near-identical shots would verify itself."""
    import torch

    from ml.rerank import KeypointVerifier

    torch.set_num_threads(6)
    refs = json.loads((WORK / "refs.json").read_text())
    rvec = np.load(WORK / "refs.npy")
    scene = json.loads((WORK / "scene.json").read_text())
    author = {f"c{r['commons_id']}": r["author"] for r in read_jsonl(MUMBAI / "photos.jsonl")}
    commons = [
        i for i, r in enumerate(refs) if r["ref_id"].startswith("c") and is_place(scene, r["path"])
    ]
    by_spot: dict[str, list[int]] = {}
    for i in commons:
        by_spot.setdefault(refs[i]["place_key"], []).append(i)
    out_path = WORK / "commons_checks.jsonl"
    done = {r["ref_id"] for r in read_jsonl(out_path)} if out_path.exists() else set()
    todo = [i for i in commons if refs[i]["ref_id"] not in done]
    log.info("%d Commons photos to check (%d checked before)", len(todo), len(done))
    verifier = KeypointVerifier(device="cpu", cache_dir=WORK / "aliked")
    t0 = time.perf_counter()
    with out_path.open("a") as f:
        for n, i in enumerate(todo, 1):
            r = refs[i]
            others = [
                j
                for j in by_spot[r["place_key"]]
                if author.get(refs[j]["ref_id"]) != author.get(r["ref_id"])
            ]
            best = sorted(others, key=lambda j: -float(rvec[j] @ rvec[i]))[:REFS_PER_SPOT]
            qf = verifier.features(ROOT / r["path"])
            inl = max(
                (verifier.inliers(qf, verifier.features(ROOT / refs[j]["path"])) for j in best),
                default=0,
            )
            row = {
                "ref_id": r["ref_id"],
                "place_key": r["place_key"],
                "author": author.get(r["ref_id"]),
                "inliers": inl,
            }
            f.write(json.dumps(row) + "\n")
            if n % 500 == 0:
                rate = (time.perf_counter() - t0) / n
                log.info("%d/%d (~%.0f min left)", n, len(todo), rate * (len(todo) - n) / 60)
    log.info("commons checks written")


def verify_search() -> None:
    """Does a search hit really show the spot it was searched for? Text matches
    are only candidates ("Gateway of India" also finds the Taj next to it, or a
    restaurant of that name). Keypoints against the spot's Commons category
    photos by other photographers decide, with the same bar as everywhere else,
    and a near-duplicate of the hit never counts as its partner."""
    import torch

    from ml.rerank import KeypointVerifier

    torch.set_num_threads(6)
    refs = json.loads((WORK / "refs.json").read_text())
    rvec = np.load(WORK / "refs.npy")
    scene = json.loads((WORK / "scene.json").read_text())
    author = {f"c{r['commons_id']}": r["author"] for r in read_jsonl(MUMBAI / "photos.jsonl")}
    author |= {r["ref_id"]: r["author"] for r in read_jsonl(MUMBAI / "search.jsonl")}
    # Partners: the spot's Commons CATEGORY photos only. Letting search hits
    # verify each other was tried and failed: two "Bombay Stock Exchange" hits
    # that both showed Rajabai Clock Tower matched each other. Agreement proves
    # the same place, not the place that was searched for; a category photo is
    # what anchors the label.
    by_spot: dict[str, list[int]] = {}
    for i, r in enumerate(refs):
        if r["ref_id"].startswith("c") and is_place(scene, r["path"]):
            by_spot.setdefault(r["place_key"], []).append(i)
    out_path = WORK / "search_checks.jsonl"
    done = {r["ref_id"] for r in read_jsonl(out_path)} if out_path.exists() else set()
    todo = [
        i
        for i, r in enumerate(refs)
        if r["ref_id"][0] in "so" and r["ref_id"] not in done and is_place(scene, r["path"])
    ]
    log.info("%d search hits to check", len(todo))
    from ml.datasets import DHASH_NEAR_DUPLICATE_BITS, dhash

    hashes: dict[int, int] = {}

    def hash_of(j: int) -> int:
        if j not in hashes:
            hashes[j] = dhash(ROOT / refs[j]["path"])
        return hashes[j]

    verifier = KeypointVerifier(device="cpu", cache_dir=WORK / "aliked")
    with out_path.open("a") as f:
        for i in todo:
            r = refs[i]
            # Not the same photo twice: a Flickr photo is often on Commons too,
            # under another name, and would "verify" itself.
            h = hash_of(i)
            others = [
                j for j in by_spot.get(r["place_key"], [])
                if j != i and author.get(refs[j]["ref_id"]) != author.get(r["ref_id"])
                and bin(h ^ hash_of(j)).count("1") > DHASH_NEAR_DUPLICATE_BITS
            ]  # fmt: skip
            best = sorted(others, key=lambda j: -float(rvec[j] @ rvec[i]))[: REFS_PER_SPOT + 2]
            qf = verifier.features(ROOT / r["path"])
            inl = max(
                (verifier.inliers(qf, verifier.features(ROOT / refs[j]["path"])) for j in best),
                default=0,
            )
            row = {"ref_id": r["ref_id"], "place_key": r["place_key"],
                   "author": author.get(r["ref_id"]), "inliers": inl}  # fmt: skip
            f.write(json.dumps(row) + "\n")
    log.info("search checks written")


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument(
        "step",
        choices=["embed", "verify-street", "verify-commons", "verify-search"],
    )
    p.add_argument("--device", default="cpu", help="for keypoints")
    p.add_argument("--min-inliers", type=int, default=MIN_INLIERS)
    a = p.parse_args(argv)
    if a.step == "embed":
        embed()
    elif a.step == "verify-street":
        verify_street()
    elif a.step == "verify-commons":
        verify_commons()
    else:
        verify_search()


if __name__ == "__main__":
    main()
