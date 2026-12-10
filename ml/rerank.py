"""Find, then verify (ADR-003): keypoint re-ranking with ALIKED + LightGlue + RANSAC.

The embedding search is fast but can confuse two similar-looking places. So
for the top candidates we check the geometry:

  1. ALIKED finds up to 512 distinctive points (corners, edges, window
     frames...) in the uploaded photo and in each candidate's reference photo.
  2. LightGlue pairs points between the two photos.
  3. MAGSAC (a robust RANSAC) keeps only the pairs consistent with one real
     3D scene seen from two cameras: the "inliers".

Many inliers means the same physical place; a handful means a coincidence.
The final score is the embedding similarity plus a bonus for inliers:

    score = similarity + weight * min(inliers, CAP) / CAP

`weight` is chosen on val photos, never on test.

All three parts have permissive licences: kornia (Apache-2.0), LightGlue
(Apache-2.0), ALIKED (BSD-3). SuperPoint is avoided (non-commercial weights).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np

MAX_KEYPOINTS = 512
LONG_SIDE = 640  # resize photos so their longer side is this many pixels
MIN_MATCHES = 8  # a fundamental matrix needs at least 8 point pairs
RANSAC_PX = 1.5  # max distance (pixels) from the epipolar line to count as an inlier
INLIER_CAP = 60  # inliers above this add no extra bonus


@dataclass
class Features:
    keypoints: np.ndarray  # (N, 2) float32, in pixels of the resized image
    descriptors: np.ndarray  # (N, 128) float32
    size: tuple[int, int]  # (height, width) of the resized image


def rerank_score(similarity: float, inliers: int, weight: float) -> float:
    return similarity + weight * min(inliers, INLIER_CAP) / INLIER_CAP


def ransac_inliers(pts0: np.ndarray, pts1: np.ndarray) -> int:
    """Pairs consistent with one fundamental matrix (two views of one scene)."""
    import cv2

    if len(pts0) < MIN_MATCHES:
        return 0
    try:
        _, mask = cv2.findFundamentalMat(pts0, pts1, cv2.USAC_MAGSAC, RANSAC_PX, 0.999, 10_000)
    except cv2.error:
        # Degenerate points (all on one line, or repeated) admit no geometry.
        return 0
    return int(mask.sum()) if mask is not None else 0


class KeypointVerifier:
    """ALIKED features + LightGlue matching + MAGSAC, with an on-disk feature cache."""

    def __init__(self, device: str = "cpu", cache_dir: Path | None = None):
        import kornia.feature as KF
        import torch

        self.torch = torch
        self.KF = KF
        self.device = torch.device(device)
        self.extractor = KF.ALIKED.from_pretrained(
            "aliked-n16", max_num_keypoints=MAX_KEYPOINTS, device=self.device
        ).eval()
        self.matcher = KF.LightGlueMatcher("aliked").to(self.device).eval()
        self.cache_dir = cache_dir
        if cache_dir:
            cache_dir.mkdir(parents=True, exist_ok=True)

    # -- features ----------------------------------------------------------------

    def _load(self, path: Path):
        from PIL import Image, ImageOps

        with Image.open(path) as im:
            img = ImageOps.exif_transpose(im).convert("RGB")
        scale = LONG_SIDE / max(img.size)
        if scale < 1:
            img = img.resize(
                (round(img.width * scale), round(img.height * scale)), Image.Resampling.BILINEAR
            )
        arr = np.asarray(img, dtype=np.float32) / 255.0
        return self.torch.from_numpy(arr).permute(2, 0, 1)[None].to(self.device)

    def features(self, path: Path, cache: bool = True) -> Features:
        """cache=False for a photo whose features must not outlive it (a kept
        photo the person can delete)."""
        use_cache, cache = cache, None
        if self.cache_dir and use_cache:
            key = hashlib.sha1(str(Path(path).resolve()).encode()).hexdigest()[:20]
            cache = self.cache_dir / f"{key}.npz"
            if cache.exists():
                d = np.load(cache)
                return Features(d["kp"], d["desc"].astype(np.float32), tuple(d["size"]))
        x = self._load(path)
        with self.torch.inference_mode():
            out = self.extractor(x)  # one result per image in the batch
        kp, desc = _unpack(out[0] if isinstance(out, list | tuple) else out)
        feats = Features(kp, desc, (int(x.shape[2]), int(x.shape[3])))
        if cache is not None:
            np.savez_compressed(
                cache, kp=kp, desc=desc.astype(np.float16), size=np.array(feats.size)
            )
        return feats

    # -- matching ---------------------------------------------------------------------

    def inliers(self, a: Features, b: Features) -> int:
        return self.match_counts(a, b)[1]

    def match_counts(self, a: Features, b: Features) -> tuple[int, int]:
        """(LightGlue matches, RANSAC inliers) between two photos."""
        if len(a.keypoints) < MIN_MATCHES or len(b.keypoints) < MIN_MATCHES:
            return 0, 0
        torch, KF = self.torch, self.KF

        def lafs(kp):
            centers = torch.from_numpy(kp)[None].to(self.device)
            return KF.laf_from_center_scale_ori(
                centers, torch.ones(1, len(kp), 1, 1, device=self.device)
            )

        with torch.inference_mode():
            _, idxs = self.matcher(
                torch.from_numpy(a.descriptors).to(self.device),
                torch.from_numpy(b.descriptors).to(self.device),
                lafs(a.keypoints),
                lafs(b.keypoints),
                hw1=a.size,
                hw2=b.size,
            )
        idxs = idxs.cpu().numpy()
        if len(idxs) < MIN_MATCHES:
            return len(idxs), 0
        return len(idxs), ransac_inliers(a.keypoints[idxs[:, 0]], b.keypoints[idxs[:, 1]])


def _unpack(out) -> tuple[np.ndarray, np.ndarray]:
    """kornia's ALIKED returns per-image keypoints/descriptors; normalise to NumPy."""
    kp = out["keypoints"] if isinstance(out, dict) else out.keypoints
    desc = out["descriptors"] if isinstance(out, dict) else out.descriptors
    kp = kp[0] if kp.ndim == 3 else kp
    desc = desc[0] if desc.ndim == 3 else desc
    return kp.float().cpu().numpy(), desc.float().cpu().numpy()
