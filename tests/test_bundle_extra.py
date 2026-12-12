"""The Mumbai extra vectors must come from the model being bundled (ml/bundle.py)."""

import numpy as np
import pytest

from ml import bundle


def write(path, model=None):
    data = {"photo_ids": np.array(["1"]), "place_keys": np.array(["Q1"]),
            "vectors": np.zeros((1, 4), np.float32)}  # fmt: skip
    if model:
        data["model"] = np.array(model)
    np.savez(path, **data)


def test_the_live_models_old_file_is_still_used_for_it(tmp_path, monkeypatch):
    monkeypatch.setattr(bundle, "PROCESSED_DIR", tmp_path)
    (tmp_path / "mumbai").mkdir()
    write(tmp_path / "mumbai" / "index_extra.npz")  # made before files named a model
    assert bundle.mumbai_extra(bundle.LIVE_EXTRA_MODEL).name == "index_extra.npz"


def test_another_models_vectors_are_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(bundle, "PROCESSED_DIR", tmp_path)
    (tmp_path / "mumbai").mkdir()
    write(tmp_path / "mumbai" / "index_extra.npz")
    with pytest.raises(SystemExit, match="--export-index --model new-model"):
        bundle.mumbai_extra("new-model")


def test_a_models_own_file_wins(tmp_path, monkeypatch):
    monkeypatch.setattr(bundle, "PROCESSED_DIR", tmp_path)
    (tmp_path / "mumbai").mkdir()
    write(tmp_path / "mumbai" / "index_extra.npz")
    write(tmp_path / "mumbai" / "index_extra-new-model.npz", model="new-model")
    assert bundle.mumbai_extra("new-model").name == "index_extra-new-model.npz"
