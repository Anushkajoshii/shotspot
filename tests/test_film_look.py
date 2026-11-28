import numpy as np
from PIL import Image

from evals.film_look import apply_film_look, letterbox, look_for, make_film_look_copy


def photo(w=800, h=600):
    rng = np.random.default_rng(1)
    return Image.fromarray(rng.integers(0, 255, (h, w, 3), dtype=np.uint8))


def test_letterbox_gives_16_9_frame_with_black_bars():
    out = letterbox(photo())
    w, h = out.size
    assert abs(w / h - 16 / 9) < 0.01
    a = np.asarray(out)
    assert a[0].max() == 0 and a[-1].max() == 0  # top and bottom rows are black
    assert a[h // 2].max() > 0  # the picture is in the middle


def test_night_look_is_darker_and_bluer():
    src = photo()
    day = np.asarray(apply_film_look(src, "day"), dtype=float)
    night = np.asarray(apply_film_look(src, "night"), dtype=float)
    assert night.mean() < day.mean()
    mid = night[night.shape[0] // 2]
    assert mid[:, 2].mean() > mid[:, 0].mean()  # blue above red


def test_same_photo_always_gets_the_same_look(tmp_path):
    src = tmp_path / "a.jpg"
    photo().save(src)
    a = make_film_look_copy(src, tmp_path / "out1.jpg", "123")
    b = make_film_look_copy(src, tmp_path / "out2.jpg", "123")
    assert np.array_equal(np.asarray(Image.open(a)), np.asarray(Image.open(b)))
    assert look_for("123") == look_for("123")
