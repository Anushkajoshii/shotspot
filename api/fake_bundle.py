"""A tiny stand-in bundle for CI: real file layout, toy model, a few places.

Lets CI build the real Docker image and call the real endpoints in seconds,
without downloading the 90 MB model.

    uv run --with onnx python -m api.fake_bundle build/fake-bundle
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

from ml.bundle import BUNDLE_FILES, sha256
from ml.embedders import l2_normalise
from ml.index import Index, build_hnsw

DIM = 16


def toy_onnx(path: Path) -> None:
    import onnx
    from onnx import TensorProto, helper, numpy_helper

    w = np.random.default_rng(0).normal(size=(3, DIM)).astype(np.float32)
    graph = helper.make_graph(
        [
            helper.make_node("ReduceMean", ["pixel_values", "axes"], ["pooled"], keepdims=0),
            helper.make_node("MatMul", ["pooled", "w"], ["proj"]),
            helper.make_node("LpNormalization", ["proj"], ["embedding"], axis=1, p=2),
        ],
        "toy",
        [helper.make_tensor_value_info("pixel_values", TensorProto.FLOAT, ["N", 3, 224, 224])],
        [helper.make_tensor_value_info("embedding", TensorProto.FLOAT, ["N", DIM])],
        initializer=[
            numpy_helper.from_array(w, "w"),
            numpy_helper.from_array(np.array([2, 3], dtype=np.int64), "axes"),
        ],
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 18)])
    model.ir_version = 9
    onnx.save(model, str(path))


def build(out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    toy_onnx(out / "model.onnx")
    vecs = l2_normalise(np.random.default_rng(1).normal(size=(6, DIM)))
    keys = ["Q1", "Q1", "Q1", "Q2", "Q2", "Q2"]
    Index(build_hnsw(vecs), list(range(6)), keys, {"version": "fake-ci"}).save(out)
    catalog = {
        k: {
            "name": n,
            "city": "Mumbai",
            "country": "India",
            "lat": lat,
            "lon": 72.83,
            "precision": "spot",
            "wikidata_qid": k,
            "source": "test",
            "source_url": None,
            "photo": None,
            "productions": [],
            "productions_total": 0,
        }
        for k, n, lat in (("Q1", "Test Place One", 18.92), ("Q2", "Test Place Two", 18.95))
    }
    (out / "catalog.json").write_text(json.dumps(catalog))
    manifest = {
        "version": "fake-ci",
        "model": "toy",
        "abstain_threshold": 0.5,
        "photos_indexed": 6,
        "places_indexed": 2,
        "files": {n: sha256(out / n) for n in (*BUNDLE_FILES, "catalog.json")},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return out


if __name__ == "__main__":
    print("Fake bundle at", build(Path(sys.argv[1] if len(sys.argv) > 1 else "build/fake-bundle")))
