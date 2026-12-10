"""The self-labelling loop: photos visitors give us grow the search (ADR-023).

A spot with under 5 photos in the index is recognised first time about a
third of the time; one with 10 or more, 85-92% (ADR-022). Free photo search
has run dry for the thin spots, but visitors keep photographing them. This
turns the photos they choose to give us into new index photos, without a
person labelling each one and without letting the model teach itself its own
mistakes.

For each photo kept under KEEP_TERMS 2 or later (api/kept.py):

  1. A *claimed* spot, from the strongest signal there is:
       thumbs up             the model's answer, confirmed by the person
       thumbs down + hint    the place the person names, if it names exactly
                             one catalogue place
       no thumbs             the model's own answer (self-training), or the
                             hint when the model abstained
     Thumbs down with no usable hint gives no label.
  2. Gates, each with a reason when it fails:
       not_a_place   CLIP says the photo shows people or a sign, not a place
                     (evals/scene_filter.py); also keeps portraits out
       copy          a near-duplicate of a photo already in the index (a
                     re-upload of a Commons photo would verify itself)
       unverified    keypoints (ALIKED + LightGlue + MAGSAC, ml/rerank.py)
                     find fewer than VERIFIED_INLIERS inliers between the photo
                     and the claimed spot's Commons photos
       look_alike    a rival spot (the next RIVALS spots by embedding) has at
                     least half as many inliers: no single answer
       disagrees     keypoints prefer a rival spot over the claimed one
       repeat        a near-duplicate of a photo already accepted this run
       spot_cap      the spot already took MAX_PER_SPOT photos this run, so one
                     keen visitor can't fill a spot with their own shots
  3. Accepted photos are embedded with the released model (the same ONNX the
     API runs) and written to data/kept/index_extra.npz. The next
     `make bundle-release` adds them; `make promote` must still pass its
     gates before any of it goes live.

Keypoints don't come from the embedding model, so a wrong answer the model is
sure of can't confirm itself: that is what keeps self-training honest here.
The simulation in evals/self_label_sim.py measures how often each label
source is right, and what the loop does to held-out photos.

Every run starts from the photos kept today. A photo the person deleted, or
that passed its 6 months, is gone from the bucket and so from the next
index_extra.npz and the next release. Index ids are "k" + a hash of the
upload id, so a bundle never carries the id that can delete a photo.

    make self-label                 # fetch, label, verify, export
    make self-label ARGS=--dry-run  # report decisions, write no index file
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
KEPT = ROOT / "data" / "kept"
OUT = KEPT / "index_extra.npz"
DECISIONS = KEPT / "self_labels.jsonl"

MIN_TERMS = 2  # api/kept.py KEEP_TERMS: the wording that allows joining the search
MIN_PLACE = 0.5  # as evals/mumbai_labels.py
VERIFIED_INLIERS = 50  # as evals/mumbai_labels.py: chance matches reach ~45, real ones ~100
RIVALS = 2  # other spots checked with keypoints, the closest by embedding
REFS_PER_SPOT = 3  # partner photos per spot, the most similar Commons photos
MAX_PER_SPOT = 5  # accepted per spot per run
MIN_NAME = 5  # shorter catalogue names ("Fort") never match a hint on their own

log = logging.getLogger("self_label")


# ---- 1. A claimed spot ---------------------------------------------------------------


def normalise(text: str) -> str:
    """Lower case, accents and punctuation gone, single spaces."""
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).casefold()
    return " ".join(re.sub(r"[^\w]+", " ", text).split())


def match_hint(hint: str | None, names: dict[str, str]) -> str | None:
    """The one catalogue place a person's words name, or None.

    A place matches when its whole name appears in the hint as words
    ("the gateway of india at night" names Gateway of India). When several
    match and one name contains all the others ("India" inside "Gateway of
    India") the longest wins; otherwise the hint is ambiguous.
    """
    if not hint:
        return None
    said = f" {normalise(hint)} "
    found = {
        key: n
        for key, name in names.items()
        if len(n := normalise(name)) >= MIN_NAME and f" {n} " in said
    }
    if not found:
        return None
    longest = max(found.values(), key=len)
    winners = [k for k, n in found.items() if n == longest]
    if len(winners) == 1 and all(n in longest for n in found.values()):
        return winners[0]
    return None


def claimed_spot(row: dict, names: dict[str, str]) -> tuple[str | None, str]:
    """(place key, source) for one upload_log row. Source says whose word it is."""
    top, feedback = row.get("top1_place_key"), row.get("feedback")
    hinted = match_hint(row.get("place_hint"), names)
    if feedback is True and top:
        return top, "confirmed"
    if feedback is False:
        return (hinted, "hint") if hinted and hinted != top else (None, "rejected")
    if top and not row.get("abstained"):
        return top, "model"
    return (hinted, "hint") if hinted else (None, "no_answer")


# ---- 2. Gates ----------------------------------------------------------------------------


@dataclass
class Check:
    place: str
    inliers: int


@dataclass
class Decision:
    upload_id: str
    source: str
    claimed: str | None
    decision: str  # "accepted" or the reason it wasn't
    place_score: float | None = None
    checks: list[Check] = field(default_factory=list)

    @property
    def accepted(self) -> bool:
        return self.decision == "accepted"


def keypoint_verdict(claimed: str, checks: Sequence[Check]) -> str:
    """accepted, unverified, look_alike or disagrees, from per-spot inliers.

    The same rule as the Mumbai labels (evals/mumbai_labels.decide): the spot
    with the most inliers must clear VERIFIED_INLIERS, and no runner-up may
    reach half of it. Then it must be the spot that was claimed.
    """
    ranked = sorted(checks, key=lambda c: -c.inliers)
    if not ranked or ranked[0].inliers < VERIFIED_INLIERS:
        return "unverified"
    if len(ranked) > 1 and ranked[1].inliers >= max(VERIFIED_INLIERS, ranked[0].inliers / 2):
        return "look_alike"
    return "accepted" if ranked[0].place == claimed else "disagrees"


def near(a: int, b: int, bits: int) -> bool:
    return (a ^ b).bit_count() <= bits


def cap_per_spot(decisions: list[Decision], limit: int = MAX_PER_SPOT) -> None:
    """At most `limit` accepted photos per spot: the best verified first."""
    taken: Counter[str] = Counter()
    accepted = [d for d in decisions if d.accepted]
    for d in sorted(accepted, key=lambda d: -max((c.inliers for c in d.checks), default=0)):
        if taken[d.claimed] >= limit:
            d.decision = "spot_cap"
        else:
            taken[d.claimed] += 1


def index_id(upload_id: str) -> str:
    """The id a kept photo has in the index: not the upload id itself, which
    is what deletes a photo, so a bundle can't be used to delete anything."""
    return "k" + hashlib.sha256(upload_id.encode()).hexdigest()[:16]


# ---- Partners: the released index's own Commons photos -----------------------------


@dataclass
class Partners:
    """The released index's photos that a kept photo can be checked against:
    Commons photos with a local file (the same anchor as the Mumbai labels)."""

    place_keys: np.ndarray
    vectors: np.ndarray
    paths: list[Path]

    def spots(self, vec: np.ndarray, claimed: str, rivals: int = RIVALS) -> list[str]:
        """The claimed spot, then the closest other spots by best photo."""
        sims = self.vectors @ vec
        out = [claimed]
        for j in np.argsort(-sims):
            k = str(self.place_keys[j])
            if k not in out:
                out.append(k)
            if len(out) > rivals:
                break
        return out

    def best(self, vec: np.ndarray, spot: str, n: int = REFS_PER_SPOT) -> list[int]:
        rows = np.flatnonzero(self.place_keys == spot)
        return rows[np.argsort(-(self.vectors[rows] @ vec))][:n].tolist()


def local_paths() -> dict[str, Path]:
    """Index photo id -> local file, for Commons photos (global and Mumbai)."""
    paths: dict[str, Path] = {}
    splits = ROOT / "data" / "processed" / "splits.csv"
    if splits.exists():
        with splits.open() as f:
            for r in csv.DictReader(f):
                paths[str(r["photo_id"])] = ROOT / r["path"]
    refs = ROOT / "data" / "processed" / "mumbai" / "labels" / "refs.json"
    if refs.exists():
        for r in json.loads(refs.read_text()):
            if r["ref_id"].startswith("c"):
                paths.setdefault(r["ref_id"][1:], ROOT / r["path"])
    return paths


def load_partners(bundle: Path) -> Partners:
    from ml.index import Index

    index = Index.load(bundle)
    vectors = index.faiss_index.reconstruct_n(0, index.size)
    where = local_paths()
    rows = [
        i
        for i, pid in enumerate(index.photo_ids)
        if isinstance(pid, int) and str(pid) in where and where[str(pid)].exists()
    ]
    log.info("%d of %d index photos are Commons photos on this computer", len(rows), index.size)
    return Partners(
        place_keys=np.array([index.place_keys[i] for i in rows]),
        vectors=vectors[rows],
        paths=[where[str(index.photo_ids[i])] for i in rows],
    )


# ---- The loop ---------------------------------------------------------------------------


def label(
    rows: Iterable[dict],
    photo: dict[str, Path],
    names: dict[str, str],
    catalog: set[str],
    vectors: dict[str, np.ndarray],
    place_score: dict[str, float],
    partners: Partners,
    verifier,
    dhash_of,
    bits: int,
) -> list[Decision]:
    """Decide every kept photo. Pure apart from the verifier and hashing,
    which tests replace with fakes."""
    decisions: list[Decision] = []
    accepted_hashes: list[int] = []
    for row in rows:
        uid = row["id"]
        spot, source = claimed_spot(row, names)
        d = Decision(uid, source, spot, "no_label", place_score.get(uid))
        decisions.append(d)
        if spot is None:
            continue
        if spot not in catalog:
            d.decision = "not_in_catalogue"
            continue
        if (d.place_score or 0.0) < MIN_PLACE:
            d.decision = "not_a_place"
            continue
        vec = vectors[uid]
        spots = partners.spots(vec, spot)
        h = dhash_of(photo[uid])
        best = {s: partners.best(vec, s) for s in spots}
        if any(near(h, dhash_of(partners.paths[j]), bits) for js in best.values() for j in js):
            d.decision = "copy"
            continue
        qf = verifier.features(photo[uid], cache=False)  # nothing of it outlives the photo
        d.checks = [
            Check(s, max((verifier.inliers(qf, verifier.features(partners.paths[j]))
                          for j in js), default=0))
            for s, js in best.items()
        ]  # fmt: skip
        d.decision = keypoint_verdict(spot, d.checks)
        if d.accepted:
            if any(near(h, a, bits) for a in accepted_hashes):
                d.decision = "repeat"
            else:
                accepted_hashes.append(h)
    cap_per_spot(decisions)
    return decisions


def write_extra(decisions: list[Decision], vectors: dict[str, np.ndarray], path: Path) -> int:
    ok = [d for d in decisions if d.accepted]
    dim = next(iter(vectors.values())).shape[0] if vectors else 768
    np.savez(
        path,
        photo_ids=np.array([index_id(d.upload_id) for d in ok], dtype=str),
        place_keys=np.array([d.claimed for d in ok], dtype=str),
        vectors=np.array([vectors[d.upload_id] for d in ok], dtype=np.float32).reshape(-1, dim),
    )
    return len(ok)


def summary(decisions: list[Decision]) -> dict:
    return {
        "photos": len(decisions),
        "accepted": sum(d.accepted for d in decisions),
        "spots": len({d.claimed for d in decisions if d.accepted}),
        "decisions": dict(Counter(d.decision for d in decisions)),
        "sources": dict(Counter(d.source for d in decisions)),
        "accepted_by_source": dict(Counter(d.source for d in decisions if d.accepted)),
    }


def main(argv: Sequence[str] | None = None) -> dict:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--bundle", help="bundle version (default: api/BUNDLE_VERSION)")
    p.add_argument("--dry-run", action="store_true", help="decide, but write no index file")
    p.add_argument("--no-fetch", action="store_true", help="use the photos already in data/kept")
    a = p.parse_args(argv)

    from evals.scene_filter import score as scene_score
    from ml.datasets import DHASH_NEAR_DUPLICATE_BITS, dhash
    from ml.embedders import OnnxEmbedder
    from ml.kept_export import fetch
    from ml.rerank import KeypointVerifier

    version = a.bundle or (ROOT / "api" / "BUNDLE_VERSION").read_text().strip()
    bundle = ROOT / "bundles" / version
    if not (bundle / "index.faiss").exists():
        raise SystemExit(f"{bundle} is missing: download the released bundle first.")
    rows = (
        fetch(KEPT, min_terms=MIN_TERMS)
        if not a.no_fetch
        else [json.loads(x) for x in (KEPT / "labels.jsonl").read_text().splitlines() if x]
    )
    rows = [r for r in rows if (r.get("keep_terms") or 1) >= MIN_TERMS]
    photo = {r["id"]: KEPT / f"{r['id']}.jpg" for r in rows}
    rows = [r for r in rows if photo[r["id"]].exists()]
    log.info("%d kept photos may join the search (terms %d or later)", len(rows), MIN_TERMS)

    catalog = json.loads((bundle / "catalog.json").read_text())
    names = {k: v["name"] for k, v in catalog.items() if v.get("name")}
    paths = [photo[r["id"]] for r in rows]
    place = dict(zip(photo, scene_score([str(p) for p in paths]), strict=True)) if paths else {}
    emb = OnnxEmbedder(bundle / "model.onnx")
    vecs = dict(zip(photo, emb.embed_paths(paths), strict=True)) if paths else {}
    decisions = label(
        rows, photo, names, set(catalog), vecs, place,
        load_partners(bundle) if rows else Partners(np.array([]), np.zeros((0, 768)), []),
        KeypointVerifier(device="cpu", cache_dir=ROOT / "data" / "processed" / "aliked"),
        dhash, DHASH_NEAR_DUPLICATE_BITS,
    )  # fmt: skip
    DECISIONS.write_text(
        "".join(json.dumps({**asdict(d), "bundle": version}) + "\n" for d in decisions)
    )
    out = summary(decisions)
    if not a.dry_run:
        out["written"] = write_extra(decisions, vecs, OUT)
    print(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    main()
