"""Evaluation metrics. Each takes plain lists so they are easy to test."""

from __future__ import annotations

import math
from collections.abc import Sequence


def rank_of(truth: str, ranked: Sequence[str]) -> int | None:
    """1-based position of the right place in the ranking, or None if missing."""
    try:
        return ranked.index(truth) + 1
    except ValueError:
        return None


def recall_at_k(truths: Sequence[str], rankings: Sequence[Sequence[str]], k: int) -> float:
    """Share of queries whose right place is in the top k."""
    if not truths:
        return float("nan")
    hits = sum(1 for t, r in zip(truths, rankings, strict=True) if t in r[:k])
    return hits / len(truths)


def map_at_k(truths: Sequence[str], rankings: Sequence[Sequence[str]], k: int = 5) -> float:
    """Mean average precision at k. With one right place per query this is
    the mean of 1/rank, counting 0 when the place isn't in the top k."""
    if not truths:
        return float("nan")
    total = 0.0
    for t, r in zip(truths, rankings, strict=True):
        pos = rank_of(t, list(r[:k]))
        total += 1.0 / pos if pos else 0.0
    return total / len(truths)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(a))


def median(values: Sequence[float]) -> float:
    vals = sorted(v for v in values if not math.isnan(v))
    if not vals:
        return float("nan")
    mid = len(vals) // 2
    return vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) / 2


def percentile(values: Sequence[float], q: float) -> float:
    vals = sorted(values)
    if not vals:
        return float("nan")
    idx = min(len(vals) - 1, max(0, math.ceil(q / 100 * len(vals)) - 1))
    return vals[idx]


def abstain_report(
    known_scores: Sequence[float],
    known_correct: Sequence[bool],
    unknown_scores: Sequence[float],
    threshold: float,
) -> dict[str, float]:
    """How well a confidence threshold separates answers from "not a known spot".

    abstain_precision:      of all "not a known spot" answers, how many were right
                            (the photo really was an unknown place, or the model
                            would have been wrong anyway)
    unknown_caught:         share of unknown-place photos the model abstained on
    wrong_but_confident:    share of all answers given that were wrong
    known_answered:         share of known-place photos that got an answer
    """
    k_answer = [s >= threshold for s in known_scores]
    u_abstain = [s < threshold for s in unknown_scores]
    abstains_good = sum(u_abstain) + sum(
        1 for a, c in zip(k_answer, known_correct, strict=True) if not a and not c
    )
    abstains_all = sum(u_abstain) + sum(1 for a in k_answer if not a)
    answers = sum(k_answer) + (len(unknown_scores) - sum(u_abstain))
    wrong = sum(1 for a, c in zip(k_answer, known_correct, strict=True) if a and not c) + (
        len(unknown_scores) - sum(u_abstain)
    )
    return {
        "threshold": threshold,
        "abstain_precision": abstains_good / abstains_all if abstains_all else float("nan"),
        "unknown_caught": sum(u_abstain) / len(unknown_scores) if unknown_scores else float("nan"),
        "wrong_but_confident": wrong / answers if answers else float("nan"),
        "known_answered": sum(k_answer) / len(known_scores) if known_scores else float("nan"),
    }


def auroc(pos: Sequence[float], neg: Sequence[float]) -> float:
    """Chance a random positive scores higher than a random negative."""
    if not pos or not neg:
        return float("nan")
    wins = 0.0
    for p in pos:
        for n in neg:
            wins += 1.0 if p > n else 0.5 if p == n else 0.0
    return wins / (len(pos) * len(neg))


def pick_threshold(correct_scores: Sequence[float], reject_scores: Sequence[float]) -> float:
    """Threshold that best separates "answer" (right known matches) from
    "abstain" (unknown places and wrong matches), by balanced accuracy."""
    candidates = sorted(set(correct_scores) | set(reject_scores))
    if not candidates:
        return 0.5
    best_t, best_acc = candidates[0], -1.0
    for t in candidates:
        tpr = sum(s >= t for s in correct_scores) / max(len(correct_scores), 1)
        tnr = sum(s < t for s in reject_scores) / max(len(reject_scores), 1)
        acc = (tpr + tnr) / 2
        if acc > best_acc:
            best_t, best_acc = t, acc
    return float(best_t)


def bootstrap_ci(
    values: Sequence[float], n_resamples: int = 2000, level: float = 0.95, seed: int = 0
) -> tuple[float, float]:
    """Confidence interval for a mean (e.g. Recall@1 = mean of 0/1 hits).

    Resamples the test photos with replacement many times and reads off the
    middle `level` share of the results: how much the number could move by
    chance with a test set of this size.
    """
    import numpy as np

    vals = np.asarray(values, dtype=float)
    if len(vals) == 0:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(seed)
    means = vals[rng.integers(0, len(vals), (n_resamples, len(vals)))].mean(axis=1)
    lo, hi = np.quantile(means, [(1 - level) / 2, 1 - (1 - level) / 2])
    return (float(lo), float(hi))
