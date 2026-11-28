import pytest

from ml.datasets import (
    Row,
    check_no_leakage,
    hamming,
    make_splits,
    split_for_place,
    stable_fraction,
)


def photos_for(n_places=60, per_place=4, tmp_path=None):
    out = []
    for p in range(n_places):
        for i in range(per_place):
            rel = f"img/{p}_{i}.jpg"
            (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / rel).write_bytes(b"x")
            out.append({"place_key": f"Q{p}", "commons_id": p * 100 + i, "local_path": rel})
    return out


def unique_hash(path):
    return hash(path.name) & (2**64 - 1)


def test_stable_fraction_is_repeatable_and_spread():
    assert stable_fraction("Q1") == stable_fraction("Q1")
    vals = [stable_fraction(f"Q{i}") for i in range(2000)]
    assert 0.45 < sum(vals) / len(vals) < 0.55


def test_single_photo_places_always_train():
    assert all(split_for_place(f"Q{i}", 1) == "train" for i in range(200))


def test_splits_have_no_leakage(tmp_path):
    rows = make_splits(photos_for(tmp_path=tmp_path), hasher=unique_hash, root=tmp_path)
    check_no_leakage(rows)
    splits = {r.split for r in rows}
    assert splits == {"train", "val", "test", "unknown"}
    # every val/test place keeps at least one gallery photo, so it can be found
    for split in ("val", "test"):
        places = {r.place_key for r in rows if r.split == split}
        gallery = {r.place_key for r in rows if r.split == split and r.role == "gallery"}
        assert places == gallery


def test_photo_filed_under_two_places_is_dropped(tmp_path):
    photos = photos_for(n_places=3, tmp_path=tmp_path)
    photos.append({**photos[0], "place_key": "Q2"})  # same photo, another place
    rows = make_splits(photos, hasher=unique_hash, root=tmp_path)
    assert photos[0]["commons_id"] not in {r.photo_id for r in rows}


def test_near_duplicate_query_moves_to_gallery(tmp_path):
    photos = photos_for(n_places=80, per_place=3, tmp_path=tmp_path)
    rows = make_splits(photos, hasher=lambda p: 0, root=tmp_path)  # all images identical
    assert not [r for r in rows if r.role == "query" and r.split in ("val", "test")]


def test_leak_check_catches_a_place_in_two_splits():
    rows = [Row(1, "Q1", "train", "train", "a"), Row(2, "Q1", "test", "query", "b")]
    with pytest.raises(AssertionError, match="more than one split"):
        check_no_leakage(rows)


def test_leak_check_catches_indexed_unknown():
    with pytest.raises(AssertionError, match="indexed"):
        check_no_leakage([Row(1, "Q1", "unknown", "gallery", "a")])


def test_hamming():
    assert hamming(0b1011, 0b0001) == 2
