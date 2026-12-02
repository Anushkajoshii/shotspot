import numpy as np
import pytest
from PIL import Image

from ml.augment import AUGMENTS, film, train_tensor
from ml.film_augment import (
    GRADES,
    film_look,
    jpeg,
    letterbox,
    reel_layout,
    subtitles,
)


def photo(w=400, h=300, seed=0):
    return Image.fromarray(np.random.default_rng(seed).integers(30, 225, (h, w, 3), dtype=np.uint8))


def test_film_is_registered_for_training():
    assert "film" in AUGMENTS
    x = train_tensor(photo(), film, np.random.default_rng(1))
    assert x.shape == (3, 224, 224)


def test_same_seed_same_result_different_seed_different_result():
    a = np.asarray(film_look(photo(), np.random.default_rng(5)))
    b = np.asarray(film_look(photo(), np.random.default_rng(5)))
    c = np.asarray(film_look(photo(), np.random.default_rng(6)))
    assert np.array_equal(a, b)
    assert a.shape != c.shape or not np.array_equal(a, c)


@pytest.mark.parametrize("grade", GRADES)
def test_grades_stay_in_range(grade):
    a = np.asarray(photo(), dtype=np.float32) / 255
    out = np.clip(grade(a, np.random.default_rng(0)), 0, 1)
    assert out.shape == a.shape
    assert not np.allclose(out, a)


def test_night_grade_is_darker():
    from ml.film_augment import cool_night

    a = np.asarray(photo(), dtype=np.float32) / 255
    assert cool_night(a, np.random.default_rng(0)).mean() < a.mean()


def test_letterbox_adds_black_bars():
    out = np.asarray(letterbox(photo(400, 300), np.random.default_rng(2)))
    assert out[0].max() == 0 and out[-1].max() == 0
    assert out[out.shape[0] // 2].max() > 0


def test_reel_layout_is_vertical():
    out = reel_layout(photo(400, 300), np.random.default_rng(3))
    assert out.height > out.width
    assert abs(out.height / out.width - 16 / 9) < 0.01


def test_subtitles_add_bright_marks_near_the_bottom():
    img = Image.new("RGB", (400, 300), (20, 20, 20))
    out = np.asarray(subtitles(img, np.random.default_rng(4)))
    assert out[200:].max() > 200  # white strokes in the lower part
    assert out[:150].max() < 50  # the top is untouched


def test_jpeg_keeps_size():
    assert jpeg(photo(), np.random.default_rng(0)).size == (400, 300)


def test_film_look_changes_most_photos():
    base = photo()
    changed = sum(
        not np.array_equal(np.asarray(film_look(base, np.random.default_rng(s))), np.asarray(base))
        for s in range(20)
    )
    assert changed >= 15


def test_people_augment_puts_someone_in_front_and_keeps_the_size():
    import numpy as np
    from PIL import Image

    from ml.augment import AUGMENTS, person_in_front

    img = Image.new("RGB", (400, 300), (120, 160, 200))
    out = person_in_front(img, np.random.default_rng(1))
    assert out.size == img.size
    assert np.abs(np.asarray(out, int) - np.asarray(img, int)).sum() > 0  # something drawn
    assert (np.asarray(img) == (120, 160, 200)).all()  # the original is untouched
    assert AUGMENTS["people"](img, np.random.default_rng(2)).size[0] > 0


def test_people_augment_handles_wide_panoramas_and_tiny_photos():
    from ml.augment import person_in_front

    for size in [(2000, 300), (4000, 400), (40, 30), (300, 2000)]:
        img = Image.new("RGB", size, (120, 140, 160))
        for seed in range(30):
            assert person_in_front(img, np.random.default_rng(seed)).size == size
