import numpy as np
import pytest
from PIL import Image

pytest.importorskip("onnx")
pytest.importorskip("onnxruntime")

from api.fake_bundle import toy_onnx
from ml import embedders
from ml.embedders import OnnxEmbedder
from ml.quantize import quantize


def photos(tmp_path, n=4):
    out = []
    for i in range(n):
        p = tmp_path / f"p{i}.jpg"
        Image.fromarray(
            np.random.default_rng(i).integers(0, 255, (120, 160, 3), dtype=np.uint8)
        ).save(p)
        out.append(p)
    return out


def test_onnx_embedder_gives_unit_vectors(tmp_path):
    toy_onnx(tmp_path / "model.onnx")
    vecs = OnnxEmbedder(tmp_path / "model.onnx", threads=1).embed_paths(photos(tmp_path))
    assert vecs.shape == (4, 16)
    assert np.allclose(np.linalg.norm(vecs, axis=1), 1, atol=1e-5)


def test_int8_model_is_written_and_stays_close(tmp_path):
    toy_onnx(tmp_path / "model.onnx")
    out = quantize(tmp_path / "model.onnx", tmp_path / "int8" / "model.onnx")
    assert out.exists()
    imgs = photos(tmp_path)
    a = OnnxEmbedder(tmp_path / "model.onnx").embed_paths(imgs)
    b = OnnxEmbedder(out).embed_paths(imgs)
    assert (a * b).sum(axis=1).min() > 0.95  # int8 embeddings point the same way


def test_onnx_only_models_load_through_load_embedder(tmp_path, monkeypatch):
    monkeypatch.setattr(embedders, "MODELS_DIR", tmp_path)
    (tmp_path / "m-int8").mkdir()
    toy_onnx(tmp_path / "m-int8" / "model.onnx")
    assert isinstance(embedders.load_embedder("m-int8"), OnnxEmbedder)
