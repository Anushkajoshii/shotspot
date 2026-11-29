import math

from evals import metrics as M


def test_recall_and_map():
    truths = ["a", "b", "c"]
    rankings = [["a", "x"], ["x", "b"], ["x", "y"]]
    assert M.recall_at_k(truths, rankings, 1) == 1 / 3
    assert M.recall_at_k(truths, rankings, 5) == 2 / 3
    assert math.isclose(M.map_at_k(truths, rankings, 5), (1 + 0.5 + 0) / 3)


def test_haversine_mumbai_to_jaipur():
    assert 900 < M.haversine_km(19.076, 72.8777, 26.9124, 75.7873) < 950


def test_median_and_percentile():
    assert M.median([3, 1, 2]) == 2
    assert M.median([1, 2, 3, 4]) == 2.5
    assert M.percentile(list(range(1, 101)), 95) == 95


def test_abstain_report():
    # known: two right (0.9, 0.8), one wrong (0.4); unknown: 0.3 and 0.85
    r = M.abstain_report([0.9, 0.8, 0.4], [True, True, False], [0.3, 0.85], threshold=0.5)
    assert r["known_answered"] == 2 / 3
    assert r["unknown_caught"] == 0.5
    assert r["abstain_precision"] == 1.0  # both abstains were good calls
    assert r["wrong_but_confident"] == 1 / 3  # the 0.85 unknown was answered


def test_pick_threshold_separates_clean_scores():
    t = M.pick_threshold([0.9, 0.8, 0.85], [0.2, 0.3, 0.4])
    assert 0.4 < t <= 0.8


def test_auroc():
    assert M.auroc([0.9, 0.8], [0.1, 0.2]) == 1.0
    assert M.auroc([0.5], [0.5]) == 0.5


def test_bootstrap_ci_brackets_the_mean_and_narrows_with_more_data():
    small = [1, 0] * 20  # 40 photos, mean 0.5
    big = [1, 0] * 500  # 1000 photos, mean 0.5
    lo_s, hi_s = M.bootstrap_ci(small)
    lo_b, hi_b = M.bootstrap_ci(big)
    assert lo_s < 0.5 < hi_s and lo_b < 0.5 < hi_b
    assert (hi_b - lo_b) < (hi_s - lo_s)
    assert M.bootstrap_ci([1, 1, 1]) == (1.0, 1.0)
