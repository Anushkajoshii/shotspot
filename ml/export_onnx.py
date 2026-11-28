"""Export the embedding model to ONNX, so the API can run without PyTorch.

The exported graph takes preprocessed images (N, 3, 224, 224) and returns
L2-normalised embeddings (N, 768): the CLS token joined with the mean of the
patch tokens, exactly as in ml/embedders.py.

Run it:  uv run --group ml python -m ml.export_onnx --model dinov2-small
Output:  models/<model>/model.onnx and export_check.json
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from data_pipeline.config import ROOT
from ml import preprocess
from ml.embedders import EMBEDDERS

OPSET = 17


def export(model_name: str, out: Path) -> Path:
    import torch
    from transformers import AutoModel

    backbone = AutoModel.from_pretrained(EMBEDDERS[model_name]).eval()

    class Embed(torch.nn.Module):
        def __init__(self, m):
            super().__init__()
            self.m = m

        def forward(self, pixel_values):
            tokens = self.m(pixel_values=pixel_values).last_hidden_state
            feats = torch.cat([tokens[:, 0], tokens[:, 1:].mean(dim=1)], dim=1)
            return torch.nn.functional.normalize(feats, dim=1)

    dummy = torch.zeros(1, 3, preprocess.CROP, preprocess.CROP)
    out.parent.mkdir(parents=True, exist_ok=True)
    torch.onnx.export(
        Embed(backbone),
        (dummy,),
        str(out),
        input_names=["pixel_values"],
        output_names=["embedding"],
        dynamic_axes={"pixel_values": {0: "batch"}, "embedding": {0: "batch"}},
        opset_version=OPSET,
        dynamo=False,
    )
    return out


def check_parity(model_name: str, onnx_path: Path, image_paths: Sequence[Path]) -> dict:
    """Compare ONNX + our preprocessing against PyTorch + the HF processor."""
    import onnxruntime as ort

    from ml.embedders import DinoV2Embedder

    ref = DinoV2Embedder(EMBEDDERS[model_name], device="cpu").embed_paths(list(image_paths))
    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    imgs = [preprocess.open_image(Path(p).read_bytes()) for p in image_paths]
    ours = session.run(None, {"pixel_values": preprocess.batch(imgs)})[0]
    cos = (ref * ours).sum(axis=1)
    return {
        "images": len(image_paths),
        "min_cosine": float(cos.min()),
        "mean_cosine": float(cos.mean()),
    }


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--model", default="dinov2-small")
    parser.add_argument("--check-images", type=int, default=24)
    args = parser.parse_args(argv)
    model_dir = ROOT / "models" / args.model
    onnx_path = export(args.model, model_dir / "model.onnx")
    print("Exported", onnx_path, f"({onnx_path.stat().st_size / 1e6:.0f} MB)")
    photos = sorted((ROOT / "data" / "raw" / "photos").rglob("*.jpg"))
    rng = np.random.default_rng(0)
    sample = [photos[i] for i in rng.choice(len(photos), args.check_images, replace=False)]
    result = check_parity(args.model, onnx_path, sample)
    (model_dir / "export_check.json").write_text(json.dumps(result, indent=2) + "\n")
    print("Parity with PyTorch:", result)
    if result["min_cosine"] < 0.999:
        raise SystemExit("ONNX export doesn't match PyTorch closely enough")


if __name__ == "__main__":
    main()
