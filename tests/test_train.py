import pickle

import numpy as np
import pytest
from PIL import Image

from ml.augment import AUGMENTS, basic, random_resized_crop, train_tensor
from ml.datasets import Row
from ml.embedders import resolve_model
from ml.train import PlacePhotos, TrainConfig, lr_at, training_rows


def rows():
    return [
        Row(1, "Q1", "train", "train", "a"),
        Row(2, "Q1", "train", "train", "b"),
        Row(3, "Q2", "train", "train", "c"),  # only one photo: no positive pair
        Row(4, "Q3", "val", "gallery", "d"),
        Row(5, "Q3", "val", "query", "e"),
        Row(6, "Q4", "test", "gallery", "f"),
        Row(7, "Q4", "test", "query", "g"),
    ]


def test_only_train_places_with_pairs_are_used():
    train, label_of = training_rows(rows(), min_photos=2)
    assert {r.photo_id for r in train} == {1, 2}
    assert label_of == {"Q1": 0}
    # val and test places can never leak into training
    assert not {"Q3", "Q4"} & set(label_of)


def test_learning_rate_warms_up_then_decays():
    total, warmup = 100, 10
    assert lr_at(0, total, warmup) == pytest.approx(0.1)
    assert lr_at(9, total, warmup) == pytest.approx(1.0)
    assert lr_at(10, total, warmup) == pytest.approx(1.0)
    assert lr_at(99, total, warmup) == pytest.approx(0.05, abs=0.01)
    assert lr_at(55, total, warmup) < lr_at(20, total, warmup)


def test_augmentations_keep_shape_and_vary():
    img = Image.fromarray(np.random.default_rng(0).integers(0, 255, (300, 400, 3), dtype=np.uint8))
    a = train_tensor(img, basic, np.random.default_rng(1))
    b = train_tensor(img, basic, np.random.default_rng(2))
    assert a.shape == (3, 224, 224) and a.dtype == np.float32
    assert not np.allclose(a, b)
    crop = random_resized_crop(img, np.random.default_rng(3))
    assert crop.width <= 400 and crop.height <= 300
    assert set(AUGMENTS) >= {"none", "basic"}


def test_dataset_can_be_sent_to_worker_processes():
    train, label_of = training_rows(rows(), min_photos=2)
    ds = PlacePhotos(train, label_of, "basic", seed=7)
    assert len(pickle.loads(pickle.dumps(ds))) == 2  # macOS spawns workers: must pickle
    assert ds.labels == [0, 0]


def test_resolve_model(tmp_path, monkeypatch):
    assert resolve_model("dinov2-small") == "facebook/dinov2-small"
    monkeypatch.setattr("ml.embedders.MODELS_DIR", tmp_path)
    (tmp_path / "my-ft" / "hf").mkdir(parents=True)
    (tmp_path / "my-ft" / "hf" / "config.json").write_text("{}")
    assert resolve_model("my-ft").endswith("my-ft/hf")
    with pytest.raises(KeyError):
        resolve_model("does-not-exist")


def test_default_config_is_sane():
    cfg = TrainConfig()
    assert cfg.batch_size % cfg.per_place == 0
    assert 0 < cfg.unfreeze_blocks <= 12
