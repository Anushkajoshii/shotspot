import numpy as np

from evals.smoke import check
from ml.embedders import l2_normalise
from ml.index import Index, build_hnsw
from ml.registry import full_eval_gate

BASE = {
    "bundle": "v1",
    "n": 60,
    "recall@1": 0.48,
    "recall@5": 0.70,
    "answered": 0.4,
    "right_answers": 0.95,
}


def test_smoke_gate_allows_small_noise_and_blocks_real_drops():
    ok, _ = check({**BASE, "bundle": "v2", "recall@5": 0.68}, BASE)  # -2 points
    assert ok
    ok, report = check({**BASE, "bundle": "v3", "recall@5": 0.65}, BASE)  # -5 points
    assert not ok and "FAILED" in report and "make smoke-baseline" in report
    ok, _ = check({**BASE, "recall@5": 0.75}, BASE)  # improvements always pass
    assert ok


def result(r5, precision, target=0.8):
    return {
        "test_site": {"recall@5": r5},
        "abstain": {"precision": precision},
        "calibration": {"calibrator": {"target_precision": target}},
    }


def test_promotion_needs_recall_and_the_calibration_promise():
    prod = result(0.50, 0.80)
    assert full_eval_gate(result(0.49, 0.79), prod)[0]  # within both margins
    ok, reasons = full_eval_gate(result(0.44, 0.82), prod)
    assert not ok and any("below the production floor" in r for r in reasons)
    ok, reasons = full_eval_gate(result(0.55, 0.70), prod)
    assert not ok and any("promise" in r for r in reasons)
    ok, reasons = full_eval_gate({"test_site": {"recall@5": 0.6}, "abstain": {}}, prod)
    assert not ok and any("No calibration" in r for r in reasons)


def test_leave_one_out_search_skips_the_photo_itself():
    rng = np.random.default_rng(0)
    vecs = l2_normalise(rng.normal(size=(6, 8)))
    index = Index(build_hnsw(vecs), [10, 11, 12, 20, 21, 22], ["A", "A", "A", "B", "B", "B"])
    query = vecs[[0]]  # identical to photo 10 of place A
    hits = index.search(query)[0]
    assert hits[0].photo_id == 10 and hits[0].score > 0.999
    loo = index.search(query, exclude_photo_ids={10})[0]
    assert 10 not in [h.photo_id for h in loo]
    assert loo[0].score < 0.999  # no longer a perfect self-match
