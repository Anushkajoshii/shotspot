"""Find which Mumbai spot each film still shows, without a human labelling them all.

Most TMDB backdrops show faces or rooms, not a landmark. To find the ones that
do, each still is:

  1. searched against every reference photo of every Mumbai spot (Commons and
     Mapillary), using today's model, keeping the TOP_SPOTS best spots;
  2. checked with keypoints (ALIKED + LightGlue + MAGSAC, see ml/rerank.py)
     against the REFS_PER_SPOT most similar photos of each of those spots.

A still becomes a *candidate* when the best spot has at least MIN_INLIERS
geometric inliers. Candidates are then checked by eye on contact sheets before
they enter the test set. Keypoints don't depend on the embedding model, so the
labels aren't simply "what today's model already gets right". The remaining
bias (the true spot must be in the top TOP_SPOTS) is recorded in ADR-022.

    uv run --group ml python -m evals.mumbai_labels embed
    uv run --group ml python -m evals.mumbai_labels verify
    uv run --group ml python -m evals.mumbai_labels verify-street
    uv run --group ml python -m evals.mumbai_labels verify-commons
    uv run --group ml python -m evals.mumbai_labels verify-search
    uv run --group ml python -m evals.mumbai_labels sheets
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MUMBAI = ROOT / "data" / "processed" / "mumbai"
WORK = MUMBAI / "labels"
MODEL = "dinov2-small-ft-people"
TOP_SPOTS = 10
REFS_PER_SPOT = 3
MIN_STILL_PLACE = 0.35  # looser than for references: the eye check follows
MIN_INLIERS = 30
MIN_PLACE = 0.5
# Eye checks on 70 candidates: chance matches reach ~45 inliers, real ones ~100.
VERIFIED_INLIERS = 50

log = logging.getLogger("mumbai_labels")


def is_place(scene: dict[str, float], path: str | Path) -> bool:
    """CLIP says the photo shows a place, not people or a sign (evals/scene_filter.py)."""
    return scene.get(str(path), 0.0) >= MIN_PLACE


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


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
        for r in read_jsonl(MUMBAI / "mapillary.jsonl")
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
    refs, stills = references(), read_jsonl(MUMBAI / "stills.jsonl")
    emb = load_embedder(MODEL)
    for name, rows in (("refs", refs), ("stills", stills)):
        t0 = time.perf_counter()
        vecs = emb.embed_paths([ROOT / r["path"] for r in rows])
        np.save(WORK / f"{name}.npy", vecs)
        (WORK / f"{name}.json").write_text(json.dumps(rows))
        log.info("%s: %d embedded in %.0fs", name, len(rows), time.perf_counter() - t0)


def verify(device: str) -> None:
    import torch

    from ml.rerank import KeypointVerifier

    torch.set_num_threads(6)
    refs = json.loads((WORK / "refs.json").read_text())
    stills = json.loads((WORK / "stills.json").read_text())
    rvec, svec = np.load(WORK / "refs.npy"), np.load(WORK / "stills.npy")
    keys = np.array([r["place_key"] for r in refs])
    # Only photos that show a place take part (evals/scene_filter.py): faces
    # match faces just as well as buildings match buildings.
    scene = json.loads((WORK / "scene.json").read_text())
    keep = np.array([j for j, r in enumerate(refs) if is_place(scene, r["path"])])
    rvec, keys = rvec[keep], keys[keep]
    out_path = WORK / "candidates.jsonl"
    done = (
        {json.loads(x)["still_id"] for x in out_path.read_text().splitlines()}
        if (out_path.exists())
        else set()
    )
    verifier = KeypointVerifier(device=device, cache_dir=WORK / "aliked")
    t0, n_new = time.perf_counter(), 0
    with out_path.open("a") as f:
        for i, still in enumerate(stills):
            if still["still_id"] in done or scene[still["path"]] < MIN_STILL_PLACE:
                continue
            qf = verifier.features(ROOT / still["path"])
            cands = []
            for spot, sim, js in top_spots(svec[i], rvec, keys, TOP_SPOTS, REFS_PER_SPOT):
                best = (0, 0, None)
                for j in (int(keep[x]) for x in js):
                    m, inl = verifier.match_counts(qf, verifier.features(ROOT / refs[j]["path"]))
                    if inl > best[1]:
                        best = (m, inl, refs[j]["ref_id"])
                cands.append(
                    {
                        "place": spot,
                        "sim": round(sim, 4),
                        "matches": best[0],
                        "inliers": best[1],
                        "ref_id": best[2],
                    }
                )
            row = {
                "still_id": still["still_id"],
                "production_qid": still["production_qid"],
                "title": still["title"],
                "path": still["path"],
                "cands": cands,
            }
            f.write(json.dumps(row) + "\n")
            n_new += 1
            if n_new % 200 == 0:
                f.flush()
                rate = (time.perf_counter() - t0) / n_new
                left = (len(stills) - len(done) - n_new) * rate / 60
                log.info(
                    "%d/%d stills (%.2fs each, ~%.0f min left)",
                    len(done) + n_new,
                    len(stills),
                    rate,
                    left,
                )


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


def sheets(min_inliers: int) -> None:
    """still | matched reference | the spot's canonical photo, for checking by eye.

    The third column matters: a still can truly match a street photo taken
    near a spot without showing the spot itself.
    """
    from PIL import Image, ImageDraw

    refs = {r["ref_id"]: r for r in json.loads((WORK / "refs.json").read_text())}
    names = {p["wikidata_qid"]: p["name"] for p in read_jsonl(MUMBAI / "places.jsonl")}
    canon = canonical_photos()
    picked = []
    for row in read_jsonl(WORK / "candidates.jsonl"):
        best = decide(row["cands"], min_inliers)
        if best:
            picked.append((row, best))
    picked.sort(key=lambda rb: rb[1]["inliers"])  # weakest first: they need the closest look
    out_dir = WORK / "sheets"
    out_dir.mkdir(exist_ok=True)
    w, h, per = 360, 220, 8
    for s in range(0, len(picked), per):
        chunk = picked[s : s + per]
        sheet = Image.new("RGB", (3 * w, len(chunk) * (h + 24)), "white")
        draw = ImageDraw.Draw(sheet)
        for n, (row, best) in enumerate(chunk):
            y = n * (h + 24)
            paths = (row["path"], refs[best["ref_id"]]["path"], canon.get(best["place"]))
            for col, path in enumerate(paths):
                if not path:
                    continue
                with Image.open(ROOT / path) as im:
                    im = im.convert("RGB")
                    im.thumbnail((w, h))
                    sheet.paste(im, (col * w, y + 24))
            label = f"#{s + n} {row['title'][:40]} -> {names.get(best['place'], best['place'])}"
            draw.text((4, y + 4), f"{label}  inliers={best['inliers']}", fill="black")
        sheet.save(out_dir / f"sheet_{s // per:03d}.jpg", quality=80)
    (out_dir / "index.json").write_text(
        json.dumps(
            [
                {"n": i, "still_id": r["still_id"], "place": b["place"], "inliers": b["inliers"]}
                for i, (r, b) in enumerate(picked)
            ],
            indent=1,
        )
    )
    log.info("%d candidates on %d sheets in %s", len(picked), -(-len(picked) // per), out_dir)


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument(
        "step",
        choices=["embed", "verify", "verify-street", "verify-commons", "verify-search", "sheets"],
    )
    p.add_argument("--device", default="cpu", help="for keypoints")
    p.add_argument("--min-inliers", type=int, default=MIN_INLIERS)
    a = p.parse_args(argv)
    if a.step == "embed":
        embed()
    elif a.step == "verify":
        verify(a.device)
    elif a.step == "verify-street":
        verify_street()
    elif a.step == "verify-commons":
        verify_commons()
    elif a.step == "verify-search":
        verify_search()
    else:
        sheets(a.min_inliers)


if __name__ == "__main__":
    main()
