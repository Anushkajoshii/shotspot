"""The self-labelling loop (ml/self_label.py, ADR-023): whose word labels a
photo, which gates it must pass, and that deletions reach the index."""

import json
import zlib
from pathlib import Path

import httpx
import numpy as np

from ml.self_label import (
    MAX_PER_SPOT,
    VERIFIED_INLIERS,
    Check,
    Decision,
    Partners,
    cap_per_spot,
    claimed_spot,
    index_id,
    keypoint_verdict,
    label,
    match_hint,
    summary,
    write_extra,
)

NAMES = {
    "Q1": "Gateway of India",
    "Q2": "India",
    "Q3": "Marine Drive",
    "Q4": "Fort",  # too short to match on its own
    "Q5": "Taj Mahal Palace",
    "Q6": "Taj Mahal",
}


def test_a_hint_names_one_place_or_none():
    assert match_hint("the Gateway of India at night!", NAMES) == "Q1"  # contains "India" too
    assert match_hint("marine   drive, mumbai", NAMES) == "Q3"
    assert match_hint("Taj Mahal Palace hotel", NAMES) == "Q5"  # longest name wins
    assert match_hint("near the fort", NAMES) is None  # too short to trust
    assert match_hint("Marine Drive or Gateway of India?", NAMES) is None  # two places
    assert match_hint("somewhere in Pune", NAMES) is None
    assert match_hint("Gatewayof India", NAMES) == "Q2"  # only whole words count
    assert match_hint(None, NAMES) is None


def test_the_strongest_signal_labels_the_photo():
    row = {"top1_place_key": "Q3", "abstained": False}
    assert claimed_spot({**row, "feedback": True}, NAMES) == ("Q3", "confirmed")
    assert claimed_spot({**row, "feedback": None}, NAMES) == ("Q3", "model")
    # Thumbs down: only the person's own words can label it, never the answer they rejected.
    assert claimed_spot({**row, "feedback": False}, NAMES) == (None, "rejected")
    assert claimed_spot({**row, "feedback": False, "place_hint": "Marine Drive"}, NAMES) == (
        None,
        "rejected",
    )
    assert claimed_spot(
        {**row, "feedback": False, "place_hint": "it's Gateway of India"}, NAMES
    ) == ("Q1", "hint")
    # The model abstained: a hint is all there is.
    quiet = {"top1_place_key": None, "abstained": True, "feedback": None}
    assert claimed_spot(quiet, NAMES) == (None, "no_answer")
    assert claimed_spot({**quiet, "place_hint": "Marine Drive"}, NAMES) == ("Q3", "hint")


def test_keypoints_must_confirm_the_claimed_spot_alone():
    strong, weak = VERIFIED_INLIERS * 2, VERIFIED_INLIERS - 1
    assert keypoint_verdict("Q1", [Check("Q1", strong), Check("Q3", 10)]) == "accepted"
    assert keypoint_verdict("Q1", [Check("Q1", weak), Check("Q3", 5)]) == "unverified"
    assert keypoint_verdict("Q1", [Check("Q1", strong), Check("Q3", strong // 2)]) == "look_alike"
    assert keypoint_verdict("Q1", [Check("Q1", 20), Check("Q3", strong)]) == "disagrees"
    assert keypoint_verdict("Q1", []) == "unverified"


def test_one_spot_takes_at_most_a_few_photos_per_run_best_first():
    ds = [
        Decision(f"u{i}", "model", "Q1", "accepted", 0.9, [Check("Q1", 60 + i)])
        for i in range(MAX_PER_SPOT + 2)
    ]
    cap_per_spot(ds)
    kept = [d.upload_id for d in ds if d.accepted]
    assert len(kept) == MAX_PER_SPOT and "u0" not in kept and "u1" not in kept


def test_the_index_never_carries_the_id_that_deletes_a_photo():
    uid = "8c6a1f3e-1111-4222-8333-444455556666"
    assert index_id(uid).startswith("k") and uid not in index_id(uid)
    assert index_id(uid) == index_id(uid) and len(index_id(uid)) == 17


class FakeVerifier:
    """Inliers by (photo, partner) file name; records whether caching was asked for."""

    def __init__(self, inliers: dict[tuple[str, str], int]):
        self.inliers_of = inliers
        self.cached: dict[str, bool] = {}

    def features(self, path: Path, cache: bool = True):
        self.cached[path.name] = cache
        return path.name

    def inliers(self, a, b):
        return self.inliers_of.get((a, b), 0)


def run(rows, inliers, scene=None, hashes=None, catalog=("Q1", "Q3")):
    # Two spots, two partner photos each; every kept photo looks like Q1 most.
    partners = Partners(
        place_keys=np.array(["Q1", "Q1", "Q3", "Q3"]),
        vectors=np.eye(4, dtype=np.float32),
        paths=[Path(f"p{i}.jpg") for i in range(4)],
    )
    vec = np.array([1.0, 0.5, 0.2, 0.1], np.float32)
    photo = {r["id"]: Path(f"{r['id']}.jpg") for r in rows}
    hashes = hashes or {}
    verifier = FakeVerifier(inliers)
    ds = label(
        rows, photo, NAMES, set(catalog), {r["id"]: vec for r in rows},
        scene or {r["id"]: 0.9 for r in rows}, partners, verifier,
        lambda p: hashes.get(p.name, zlib.crc32(p.name.encode()) << 32), 4,
    )  # fmt: skip
    return {d.upload_id: d.decision for d in ds}, verifier, ds


def test_the_loop_accepts_only_what_keypoints_confirm():
    q1 = {"top1_place_key": "Q1", "abstained": False}
    rows = [
        {"id": "ok", **q1, "feedback": True},
        {"id": "weak", **q1},
        {"id": "wrong", **q1},  # the model was sure, the geometry says Q3
        {"id": "people", **q1},
        {"id": "nolabel", **q1, "feedback": False},
        {"id": "hinted", "top1_place_key": None, "abstained": True,
         "place_hint": "Marine Drive"},
    ]  # fmt: skip
    inliers = {
        ("ok.jpg", "p0.jpg"): 120,
        ("weak.jpg", "p1.jpg"): 30,
        ("wrong.jpg", "p0.jpg"): 20,
        ("wrong.jpg", "p2.jpg"): 140,
        ("people.jpg", "p0.jpg"): 200,
        ("hinted.jpg", "p3.jpg"): 90,
    }
    scene = {r["id"]: 0.9 for r in rows} | {"people": 0.1}
    got, verifier, ds = run(rows, inliers, scene)
    assert got == {
        "ok": "accepted",
        "weak": "unverified",
        "wrong": "disagrees",
        "people": "not_a_place",
        "nolabel": "no_label",
        "hinted": "accepted",
    }
    # A kept photo's keypoints are never cached: nothing of it outlives the photo.
    assert verifier.cached["ok.jpg"] is False and verifier.cached["p0.jpg"] is True
    s = summary(ds)
    assert s["accepted"] == 2 and s["accepted_by_source"] == {"confirmed": 1, "hint": 1}


def test_copies_and_repeats_are_left_out():
    q1 = {"top1_place_key": "Q1", "abstained": False, "feedback": True}
    rows = [{"id": "a", **q1}, {"id": "b", **q1}, {"id": "copy", **q1}]
    inliers = {(f"{r['id']}.jpg", "p0.jpg"): 100 for r in rows}
    far = 0xFFFF << 40
    hashes = {"a.jpg": 0b1, "b.jpg": 0b11, "copy.jpg": far, "p0.jpg": far | 1 << 20}
    got, *_ = run(rows, inliers, hashes=hashes)
    # b is a near-duplicate of a (1 bit), copy of a partner photo already indexed.
    assert got == {"a": "accepted", "b": "repeat", "copy": "copy"}


def test_a_spot_outside_the_catalogue_is_never_added():
    rows = [{"id": "x", "top1_place_key": "Q9", "abstained": False, "feedback": True}]
    got, *_ = run(rows, {})
    assert got == {"x": "not_in_catalogue"}


def test_accepted_photos_join_the_next_index_once(tmp_path):
    from ml.index import build_from_embeddings

    ds = [
        Decision("u1", "confirmed", "Q1", "accepted", 0.9, [Check("Q1", 80)]),
        Decision("u2", "model", "Q1", "unverified", 0.9, [Check("Q1", 10)]),
    ]
    vecs = {"u1": np.ones(4, np.float32) / 2, "u2": np.zeros(4, np.float32)}
    extra = tmp_path / "kept.npz"
    assert write_extra(ds, vecs, extra) == 1
    empty = tmp_path / "none.npz"
    assert write_extra([], {}, empty) == 0

    model = tmp_path / "model"
    model.mkdir()
    np.save(model / "embeddings.npy", np.eye(4, dtype=np.float32)[:2])
    np.save(model / "photo_ids.npy", np.array([11, 12]))
    (model / "embed_info.json").write_text(json.dumps({"model": "m"}))
    splits = tmp_path / "splits.csv"
    splits.write_text(
        "photo_id,place_key,split,role,path\n11,Q1,train,train,a.jpg\n12,Q2,train,train,b.jpg\n"
    )
    index = build_from_embeddings(
        model, splits, all_photos=True, extra=[empty, extra], allowed_places={"Q1", "Q2"}
    )
    assert index.photo_ids == [11, 12, index_id("u1")]
    assert index.manifest["self_labelled_photos"] == 1


def test_a_deleted_photo_leaves_this_computer_too(tmp_path, monkeypatch):
    from ml import kept_export

    (tmp_path / "gone.jpg").write_bytes(b"old copy")
    (tmp_path / "still.jpg").write_bytes(b"kept")

    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/rest/v1/upload_log":
            assert "keep_terms" in req.url.params["select"]
            return httpx.Response(200, json=[{"id": "still", "keep_terms": 2},
                                             {"id": "new", "keep_terms": 2},
                                             {"id": "old", "keep_terms": None}])  # fmt: skip
        if req.url.path.endswith("/new.jpg"):
            return httpx.Response(200, content=b"jpeg")
        assert not req.url.path.endswith("/old.jpg")  # first wording: never downloaded
        return httpx.Response(404)

    with httpx.Client(transport=httpx.MockTransport(handler), base_url="https://db") as c:
        rows = kept_export.fetch(tmp_path, client=c, min_terms=2)
    assert [r["id"] for r in rows] == ["still", "new"]
    assert sorted(p.name for p in tmp_path.glob("*.jpg")) == ["new.jpg", "still.jpg"]
