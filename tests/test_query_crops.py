"""Query views for the multi-crop experiment (evals/query_crops.py, ADR-034)."""

import numpy as np
from PIL import Image

from evals.query_crops import square, views
from ml import preprocess as P


def photo(w, h):
    rng = np.random.default_rng(0)
    return Image.fromarray((rng.random((h, w, 3)) * 255).astype("uint8"))


def test_the_centre_view_is_what_the_api_embeds():
    for w, h in ((500, 300), (300, 500), (400, 400)):
        img = photo(w, h)
        assert np.allclose(views(img)["centre"], P.to_tensor(img), atol=1e-6)


def test_side_squares_reach_both_ends_of_the_long_side():
    wide = Image.new("RGB", (426, 256))
    assert square(wide, 0.0).size == square(wide, 1.0).size == (P.CROP, P.CROP)
    tall = photo(256, 426)
    assert np.array_equal(np.asarray(square(tall, 1.0)), np.asarray(tall)[426 - 224 :, 16:240])
