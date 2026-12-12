"""A keypoint check small enough for the free API server (ADR-034).

SIFT keypoints (OpenCV), Lowe's ratio test, then MAGSAC on the fundamental
matrix: the inliers are matches consistent with one real 3D scene. No torch,
so it fits Render's free plan (512 MB, a tenth of a CPU), unlike ALIKED +
LightGlue (ml/rerank.py). SIFT's patent expired in 2020; OpenCV ships it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

MAX_SIDE = 640  # photos are shrunk to this long side first
MAX_FEATURES = 1024
RATIO = 0.8  # Lowe's ratio test
MIN_MATCHES = 8  # a fundamental matrix needs at least 8 pairs
RANSAC_PX = 2.0


@dataclass
class SiftFeatures:
    points: np.ndarray  # (n, 2) float32, in the shrunk photo's pixels
    descriptors: np.ndarray  # (n, 128) float32


def _gray(img: Image.Image) -> np.ndarray:
    img = img.convert("L")
    scale = MAX_SIDE / max(img.size)
    if scale < 1:
        img = img.resize(
            (round(img.width * scale), round(img.height * scale)), Image.Resampling.BILINEAR
        )
    return np.asarray(img, dtype=np.uint8)


class SiftVerifier:
    def __init__(self) -> None:
        import cv2

        self.cv2 = cv2
        self.sift = cv2.SIFT_create(nfeatures=MAX_FEATURES)
        self.matcher = cv2.BFMatcher(cv2.NORM_L2)
        self._cache: dict[str, SiftFeatures] = {}

    def features_of(self, img: Image.Image) -> SiftFeatures:
        kp, desc = self.sift.detectAndCompute(_gray(img), None)
        if desc is None:
            return SiftFeatures(np.zeros((0, 2), np.float32), np.zeros((0, 128), np.float32))
        return SiftFeatures(np.array([k.pt for k in kp], np.float32), desc.astype(np.float32))

    def features(self, path: Path) -> SiftFeatures:
        key = str(path)
        if key not in self._cache:
            with Image.open(path) as im:
                self._cache[key] = self.features_of(im)
        return self._cache[key]

    def inliers(self, a: SiftFeatures, b: SiftFeatures) -> int:
        if len(a.descriptors) < 2 or len(b.descriptors) < 2:
            return 0
        pairs = self.matcher.knnMatch(a.descriptors, b.descriptors, k=2)
        good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < RATIO * p[1].distance]
        if len(good) < MIN_MATCHES:
            return 0
        pa = a.points[[m.queryIdx for m in good]]
        pb = b.points[[m.trainIdx for m in good]]
        try:
            _, mask = self.cv2.findFundamentalMat(pa, pb, self.cv2.USAC_MAGSAC, RANSAC_PX, 0.999)
        except self.cv2.error:  # degenerate points (e.g. all on one spot): no 3D scene
            return 0
        return 0 if mask is None else int(mask.sum())
