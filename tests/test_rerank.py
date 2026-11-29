import numpy as np
import pytest

from evals.run_rerank import evaluate, rank
from ml.rerank import INLIER_CAP, rerank_score


def test_rerank_score_adds_a_capped_bonus():
    assert rerank_score(0.7, 0, 0.3) == pytest.approx(0.7)
    assert rerank_score(0.7, INLIER_CAP, 0.3) == pytest.approx(1.0)
    assert rerank_score(0.7, 10 * INLIER_CAP, 0.3) == pytest.approx(1.0)  # capped


def test_ransac_finds_a_real_camera_move_and_rejects_noise():
    cv2 = pytest.importorskip("cv2")  # noqa: F841
    from ml.rerank import ransac_inliers

    rng = np.random.default_rng(0)
    # 3D points seen by two cameras -> geometrically consistent pairs
    pts3d = np.c_[rng.uniform(-1, 1, (200, 2)), rng.uniform(4, 8, 200)]
    k = np.array([[500, 0, 320], [0, 500, 240], [0, 0, 1.0]])

    def project(p, t):
        q = (k @ (p + t).T).T
        return (q[:, :2] / q[:, 2:]).astype(np.float32)

    a, b = project(pts3d, np.zeros(3)), project(pts3d, np.array([0.3, 0.0, 0.0]))
    assert ransac_inliers(a, b) > 150
    noise = rng.uniform(0, 640, (200, 2)).astype(np.float32)
    assert ransac_inliers(a, noise) < 60
    assert ransac_inliers(a[:5], b[:5]) == 0  # too few points


def cand(place, sim, inliers):
    return {"place": place, "sim": sim, "matches": inliers, "inliers": inliers}


def test_rank_lets_strong_geometry_overtake_a_slightly_better_embedding():
    cands = [cand("A", 0.80, 2), cand("B", 0.78, 55)]
    assert rank(cands, "inliers", 0.0)[0][0] == "A"
    assert rank(cands, "inliers", 0.2)[0][0] == "B"


def queries(geometry_helps: bool):
    out = []
    for split in ("val", "test"):
        for i in range(30):
            good = 40 if geometry_helps else 5
            out.append(
                {
                    "split": split,
                    "kind": "site",
                    "truth": f"P{i}",
                    "cands": [cand(f"X{i}", 0.80, 5), cand(f"P{i}", 0.78, good)],
                }
            )
        for i in range(10):
            out.append(
                {"split": split, "kind": "unknown", "truth": None, "cands": [cand(f"U{i}", 0.6, 5)]}
            )
    out += [{**q, "kind": "film_look"} for q in out if q["split"] == "test" and q["truth"]]
    return {"model": "m", "top_k": 2, "queries": out}


def test_tuning_on_val_picks_a_weight_only_when_it_helps():
    helps = evaluate(queries(True), {})
    assert helps["rerank"]["weight"] > 0
    assert helps["test_site"]["recall@1"] == 1.0
    useless = evaluate(queries(False), {})
    assert useless["rerank"]["weight"] == 0.0  # ties go to the simplest option


def test_degenerate_points_give_zero_inliers_instead_of_crashing():
    pytest.importorskip("cv2")
    from ml.rerank import ransac_inliers

    same = np.tile(np.array([[10.0, 20.0]], dtype=np.float32), (30, 1))
    line = np.c_[np.arange(30), np.arange(30)].astype(np.float32)
    assert ransac_inliers(same, same) == 0
    assert ransac_inliers(line, line * 2) >= 0  # must not raise
