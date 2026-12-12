"""The close-call swap rule (evals/close_calls.py, ADR-034)."""

from evals.close_calls import Call, Rule, score


def call(truth, first, second, gap, i1, i2):
    return Call("test", "p", truth, first, second, gap, inliers_first=i1, inliers_second=i2)


def test_swaps_only_close_calls_with_clearly_more_inliers():
    rule = Rule(gap=0.02, min_inliers=30, ratio=2.0)
    assert rule.swaps(call("B", "A", "B", 0.01, 10, 40))
    assert not rule.swaps(call("B", "A", "B", 0.03, 10, 40))  # not close
    assert not rule.swaps(call("B", "A", "B", 0.01, 25, 40))  # not clearly more
    assert not rule.swaps(call("B", "A", "B", 0.01, 0, 20))  # too few to trust
    assert rule.swaps(call("B", "A", "B", 0.01, 0, 30))  # none for the first counts as 1


def test_score_counts_fixes_and_breaks():
    calls = [
        call("B", "A", "B", 0.01, 5, 60),  # fixed
        call("A", "A", "B", 0.01, 5, 60),  # broken
        call("A", "A", "B", 0.20, 5, 60),  # far apart: untouched, right
        call("C", "A", "B", 0.01, 5, 5),  # wrong either way
    ]
    rule = Rule(0.02, 30, 2.0)
    assert score(calls, 5, None) == {"right": 2, "fixed": 0, "broken": 0, "n": 5}
    assert score(calls, 5, rule) == {"right": 2, "fixed": 1, "broken": 1, "n": 5}
