import numpy as np
import pytest

from ml import calibrate as C
from ml.index import PlaceHit


def hits(*scores, votes=1):
    return [PlaceHit(f"Q{i}", s, i, votes if i == 0 else 1) for i, s in enumerate(scores)]


def test_features_are_similarity_margin_and_vote_share():
    f = C.features(hits(0.9, 0.7, votes=10))
    assert f == pytest.approx([0.9, 0.2, 10 / C.K_PHOTOS])
    assert C.features(hits(0.8)) == pytest.approx([0.8, 0.8, 1 / C.K_PHOTOS])
    assert C.features([]).tolist() == [0, 0, 0]


def test_fit_learns_that_a_bigger_margin_means_more_likely_right():
    rng = np.random.default_rng(0)
    margin = rng.uniform(0, 0.3, 2000)
    right = rng.uniform(size=2000) < margin / 0.3  # bigger margin, more often right
    x = np.c_[rng.uniform(0.6, 0.9, 2000), margin, rng.uniform(0, 0.2, 2000)]
    cal = C.fit(x, right)
    lo, hi = cal.proba(np.array([[0.75, 0.02, 0.1], [0.75, 0.28, 0.1]]))
    assert hi > 0.8 > 0.2 > lo
    ece, _ = C.expected_calibration_error(cal.proba(x), right)
    assert ece < 0.05  # well calibrated on its own data


def test_threshold_meets_the_precision_target_while_answering_as_much_as_possible():
    probs = [0.95, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4]
    right = [True, True, True, False, True, False, False]
    thr = C.threshold_for_precision(probs, right, 0.8)
    assert thr == 0.6  # top 5 answered: 4 of 5 right = 80%
    assert C.threshold_for_precision(probs, right, 1.0) == 0.8
    assert C.threshold_for_precision([0.9], [False], 0.8) > 1  # never answer


def test_precision_coverage_report():
    r = C.precision_coverage(
        [0.9, 0.8, 0.3, 0.2], [True, False, False, False], [True, True, True, False], threshold=0.5
    )
    assert r["precision"] == 0.5
    assert r["known_answered"] == pytest.approx(2 / 3)
    assert r["unknown_caught"] == 1.0


def test_calibrator_round_trips_through_the_bundle_manifest():
    cal = C.Calibrator(
        weights=[1.0, 2.0, 0.5],
        bias=-1.0,
        mean=[0.7, 0.1, 0.05],
        std=[0.1, 0.05, 0.02],
        threshold=0.46,
        target_precision=0.8,
    )
    again = C.Calibrator.from_dict(cal.to_dict())
    x = np.array([0.8, 0.2, 0.1])
    assert again.proba(x) == pytest.approx(cal.proba(x))


def test_places_on_the_same_site_dont_count_as_doubt():
    from ml.calibrate import Calibrator, features
    from ml.index import PlaceHit

    hits = [PlaceHit("minar", 0.80, 1, 9), PlaceHit("complex", 0.75, 2, 9),
            PlaceHit("pillar", 0.73, 3, 17), PlaceHit("far", 0.60, 4, 2)]  # fmt: skip
    coords = {"minar": (28.5245, 77.1855), "complex": (28.5244, 77.1852),
              "pillar": (28.5246, 77.1850), "far": (28.6129, 77.2295)}  # fmt: skip
    old = features(hits)  # margin against the second place
    new = features(hits, coords=coords, same_site_km=0.25)  # against the best place elsewhere
    assert round(old[1], 2) == 0.05 and round(new[1], 2) == 0.20
    assert old[0] == new[0] and old[2] == new[2]
    # A bundle fitted before this change keeps measuring the old way.
    cal = Calibrator(weights=[1, 1, 1], bias=0, mean=[0, 0, 0], std=[1, 1, 1])
    assert list(cal.signals(hits, coords)) == list(old)
    cal.same_site_km = 0.25
    assert list(cal.signals(hits, coords)) == list(new)
