"""The torch-free keypoint check (ml/sift_verify.py, ADR-034)."""

import numpy as np
import pytest
from PIL import Image, ImageDraw

pytest.importorskip("cv2")
from ml.sift_verify import SiftVerifier


def scene(seed=1, size=(480, 360)):
    """Shapes at random places: plenty of corners for SIFT."""
    rng = np.random.default_rng(seed)
    img = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(img)
    for _ in range(120):
        x, y = rng.integers(0, size[0]), rng.integers(0, size[1])
        r = int(rng.integers(4, 24))
        colour = tuple(int(c) for c in rng.integers(0, 255, 3))
        if rng.random() < 0.5:
            d.rectangle((x, y, x + r, y + r), fill=colour)
        else:
            d.ellipse((x, y, x + r, y + 2 * r), outline=colour, width=3)
    return img


def test_same_scene_moved_has_far_more_inliers_than_another():
    v = SiftVerifier()
    a = scene()
    moved = a.crop((30, 20, 470, 350)).resize((480, 360))
    other = scene(seed=2)
    same = v.inliers(v.features_of(a), v.features_of(moved))
    different = v.inliers(v.features_of(a), v.features_of(other))
    assert same >= 100
    assert same > 4 * different  # random shapes repeat, so a few false matches remain


def test_a_blank_photo_has_no_inliers():
    v = SiftVerifier()
    blank = Image.new("RGB", (200, 200), "grey")
    assert v.inliers(v.features_of(blank), v.features_of(scene())) == 0


def test_degenerate_matches_count_as_none():
    from ml.sift_verify import SiftFeatures

    v = SiftVerifier()
    rng = np.random.default_rng(0)
    desc = rng.random((20, 128)).astype(np.float32)
    same_spot = np.zeros((20, 2), np.float32)  # every point in one place
    a, b = SiftFeatures(same_spot, desc), SiftFeatures(same_spot, desc.copy())
    assert v.inliers(a, b) == 0
