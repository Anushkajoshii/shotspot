"""Calibrated "not a known spot" (ADR-004).

Raw similarity is a poor answer to "is this right?". On val, the gap between
the best and the second-best place (the margin) predicts correctness much
better. So we combine three cheap signals from the search:

    similarity   best photo's cosine similarity
    margin       best place's similarity minus the best place elsewhere: places
                 within SAME_SITE_KM of the top one (Qutb Minar, the Qutb
                 complex and the Iron Pillar) are one site, so a close
                 runner-up there isn't doubt about where the photo is
    votes        share of the top photo hits that belong to the best place

into a probability that the top answer is right, with a small logistic
regression fitted on VAL photos (known places, plus unknown places, where any
answer is wrong). Then we pick the lowest probability at which, on val,
answers are still right at least `target_precision` of the time.

The API shows this probability as the match confidence, and answers only
above the threshold. Test photos are never used to fit or choose anything.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, field
from itertools import pairwise

import numpy as np

FEATURES = ("similarity", "margin", "votes")
K_PHOTOS = 50
SAME_SITE_KM = 0.25


def place_coords(places: Iterable[dict]) -> dict[str, tuple[float, float]]:
    """{place key: (lat, lon)} from place records (wikidata_qid or key)."""
    out = {}
    for p in places:
        key = p.get("key") or p.get("wikidata_qid")
        if key and p.get("lat") is not None and p.get("lon") is not None:
            out[key] = (float(p["lat"]), float(p["lon"]))
    return out


def _km(a: tuple[float, float], b: tuple[float, float]) -> float:
    la1, lo1, la2, lo2 = map(np.radians, (a[0], a[1], b[0], b[1]))
    h = np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2
    return float(2 * 6371.0 * np.arcsin(np.sqrt(h)))


def features(
    hits: Sequence,
    k_photos: int = K_PHOTOS,
    coords: dict[str, tuple[float, float]] | None = None,
    same_site_km: float = 0.0,
) -> np.ndarray:
    """Signals for one query from its ranked PlaceHits (score, votes).

    With coords and same_site_km > 0, the margin is measured against the best
    place more than same_site_km away from the top one."""
    if not hits:
        return np.zeros(len(FEATURES))
    s1 = hits[0].score
    rest = hits[1:]
    top = coords.get(hits[0].place_key) if coords and same_site_km > 0 else None
    if top is not None:
        rest = [
            h
            for h in rest
            if h.place_key not in coords or _km(top, coords[h.place_key]) > same_site_km
        ]
    s2 = rest[0].score if rest else 0.0
    return np.array([s1, s1 - s2, hits[0].votes / k_photos], dtype=float)


@dataclass
class Calibrator:
    weights: list[float]
    bias: float
    mean: list[float]
    std: list[float]
    threshold: float = 0.5  # probability needed to give an answer
    target_precision: float = 0.8
    features: list[str] = field(default_factory=lambda: list(FEATURES))
    # Margin against places farther than this (0 = against the second place,
    # as bundles before 2026-12 were fitted).
    same_site_km: float = 0.0

    def signals(self, hits: Sequence, coords: dict[str, tuple[float, float]]) -> np.ndarray:
        """features() measured the way this calibrator was fitted."""
        return features(hits, coords=coords, same_site_km=self.same_site_km)

    def proba(self, x: np.ndarray) -> np.ndarray:
        z = (np.atleast_2d(x) - np.array(self.mean)) / np.array(self.std)
        return 1.0 / (1.0 + np.exp(-(z @ np.array(self.weights) + self.bias)))

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Calibrator:
        return cls(**d)


def fit(x: np.ndarray, y: np.ndarray, l2: float = 1e-2, steps: int = 50) -> Calibrator:
    """Logistic regression by Newton's method on standardised features."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    mean, std = x.mean(0), x.std(0) + 1e-9
    z = np.c_[(x - mean) / std, np.ones(len(x))]
    w = np.zeros(z.shape[1])
    reg = np.diag([l2] * (z.shape[1] - 1) + [0.0])
    for _ in range(steps):
        p = 1.0 / (1.0 + np.exp(-(z @ w)))
        grad = z.T @ (p - y) + reg @ w
        hess = z.T @ (z * (p * (1 - p))[:, None]) + reg + 1e-9 * np.eye(len(w))
        step = np.linalg.solve(hess, grad)
        w -= step
        if np.abs(step).max() < 1e-8:
            break
    return Calibrator(
        weights=w[:-1].tolist(), bias=float(w[-1]), mean=mean.tolist(), std=std.tolist()
    )


def threshold_for_precision(
    probs: Sequence[float], correct: Sequence[bool], target: float
) -> float:
    """Lowest probability at which answers are right >= target of the time.

    Answering more is better as long as precision holds, so we take the
    largest set of answers that still meets the target. Returns 1.0+ (never
    answer) if no threshold reaches it.
    """
    p, c = np.asarray(probs, float), np.asarray(correct, bool)
    order = np.argsort(-p)
    hits = np.cumsum(c[order])
    precision = hits / np.arange(1, len(p) + 1)
    ok = np.flatnonzero(precision >= target)
    return float(p[order][ok[-1]]) if len(ok) else 1.0 + 1e-9


def precision_coverage(
    probs: Sequence[float], correct: Sequence[bool], known: Sequence[bool], threshold: float
) -> dict:
    """What happens at a threshold.

    precision          answers that are right
    known_answered     photos of known places that get an answer
    unknown_caught     photos of unknown places that get "not a known spot"
    """
    p, c, k = np.asarray(probs), np.asarray(correct, bool), np.asarray(known, bool)
    ans = p >= threshold
    return {
        "threshold": float(threshold),
        "precision": float(c[ans].mean()) if ans.any() else float("nan"),
        "known_answered": float(ans[k].mean()) if k.any() else float("nan"),
        "known_answered_correctly": float((ans & c)[k].mean()) if k.any() else float("nan"),
        "unknown_caught": float((~ans)[~k].mean()) if (~k).any() else float("nan"),
    }


def expected_calibration_error(
    probs: Sequence[float], correct: Sequence[bool], bins: int = 10
) -> tuple[float, list[dict]]:
    """How far stated probabilities are from how often answers are actually right."""
    p, c = np.asarray(probs, float), np.asarray(correct, float)
    edges = np.linspace(0, 1, bins + 1)
    table, ece = [], 0.0
    for lo, hi in pairwise(edges):
        m = (p >= lo) & (p < hi if hi < 1 else p <= hi)
        if m.any():
            table.append(
                {
                    "from": float(lo),
                    "to": float(hi),
                    "n": int(m.sum()),
                    "said": float(p[m].mean()),
                    "actual": float(c[m].mean()),
                }
            )
            ece += m.mean() * abs(p[m].mean() - c[m].mean())
    return float(ece), table
