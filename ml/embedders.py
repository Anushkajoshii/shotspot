"""Models that turn an image into an embedding (a vector of numbers).

Similar-looking places get vectors that point in similar directions, so
finding a place becomes "find the nearest vectors". All embeddings are
L2-normalised, so inner product = cosine similarity.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

import numpy as np


class Embedder(Protocol):
    name: str
    dim: int

    def embed_paths(self, paths: Sequence[Path], batch_size: int = 32) -> np.ndarray: ...


def l2_normalise(x: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(x, axis=1, keepdims=True)
    return (x / np.clip(norms, 1e-12, None)).astype(np.float32)


def best_device() -> str:
    import torch

    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


class DinoV2Embedder:
    """Off-the-shelf DINOv2 (Meta, Apache-2.0). The baseline before fine-tuning.

    We use the CLS token concatenated with the mean of the patch tokens, a
    common recipe for retrieval with DINOv2 that keeps both the global
    summary and the local detail.
    """

    def __init__(self, model_id: str = "facebook/dinov2-small", device: str | None = None):
        import torch
        from transformers import AutoImageProcessor, AutoModel

        self.torch = torch
        self.model_id = model_id
        self.name = model_id.split("/")[-1]
        self.device = device or best_device()
        # Fine-tuned models reuse the base model's preprocessing.
        processor_id = (
            model_id
            if (Path(model_id) / "preprocessor_config.json").exists() or not Path(model_id).exists()
            else "facebook/dinov2-small"
        )
        self.processor = AutoImageProcessor.from_pretrained(processor_id)
        self.model = AutoModel.from_pretrained(model_id).to(self.device).eval()
        self.dim = self.model.config.hidden_size * 2

    def _load(self, path: Path):
        from PIL import Image, ImageOps

        with Image.open(path) as img:
            return ImageOps.exif_transpose(img).convert("RGB")

    def embed_images(self, images: list) -> np.ndarray:
        inputs = self.processor(images=images, return_tensors="pt").to(self.device)
        with self.torch.inference_mode():
            tokens = self.model(**inputs).last_hidden_state
        cls, patches = tokens[:, 0], tokens[:, 1:].mean(dim=1)
        feats = self.torch.cat([cls, patches], dim=1).float().cpu().numpy()
        return l2_normalise(feats)

    def embed_paths(self, paths: Sequence[Path], batch_size: int = 32) -> np.ndarray:
        out = []
        for i in range(0, len(paths), batch_size):
            out.append(self.embed_images([self._load(p) for p in paths[i : i + batch_size]]))
        return np.concatenate(out) if out else np.zeros((0, self.dim), np.float32)


EMBEDDERS = {"dinov2-small": "facebook/dinov2-small", "dinov2-base": "facebook/dinov2-base"}
MODELS_DIR = Path(__file__).resolve().parent.parent / "models"


class OnnxEmbedder:
    """Runs an exported ONNX model (fp32 or int8) with our NumPy preprocessing,
    exactly like the API does. Used for models that only exist as ONNX."""

    def __init__(self, model_path: Path, threads: int | None = None):
        import onnxruntime as ort

        from ml import preprocess

        self.preprocess = preprocess
        opts = ort.SessionOptions()
        if threads:
            opts.intra_op_num_threads = threads
            opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(model_path), opts, providers=["CPUExecutionProvider"]
        )
        self.model_id = str(model_path)
        self.name = Path(model_path).parent.name
        self.device = "cpu (onnxruntime)"
        self.dim = int(self.session.get_outputs()[0].shape[-1] or 768)

    def embed_images(self, images: list) -> np.ndarray:
        out = self.session.run(None, {"pixel_values": self.preprocess.batch(images)})[0]
        return l2_normalise(out)

    def embed_paths(self, paths: Sequence[Path], batch_size: int = 32) -> np.ndarray:
        from PIL import Image, ImageOps

        out = []
        for i in range(0, len(paths), batch_size):
            imgs = []
            for p in paths[i : i + batch_size]:
                with Image.open(p) as im:
                    imgs.append(ImageOps.exif_transpose(im).convert("RGB"))
            out.append(self.embed_images(imgs))
        return np.concatenate(out) if out else np.zeros((0, self.dim), np.float32)


def resolve_model(name: str) -> str:
    """A base model name ("dinov2-small") or a fine-tuned one saved by ml.train
    (models/<name>/hf/). Returns what transformers' from_pretrained needs."""
    if name in EMBEDDERS:
        return EMBEDDERS[name]
    local = MODELS_DIR / name / "hf"
    if (local / "config.json").exists():
        return str(local)
    raise KeyError(
        f"Unknown model '{name}'. Use one of {', '.join(EMBEDDERS)} "
        f"or a fine-tuned model in models/<name>/hf/"
    )


def load_embedder(name: str, device: str | None = None) -> Embedder:
    onnx_only = MODELS_DIR / name / "model.onnx"
    if onnx_only.exists() and not (MODELS_DIR / name / "hf" / "config.json").exists():
        return OnnxEmbedder(onnx_only)  # e.g. the int8 model: ONNX is its only form
    emb = DinoV2Embedder(resolve_model(name), device=device)
    emb.name = name
    return emb
