"""int8 quantization of the embedding model (ADR-007), with a speed and accuracy report.

Dynamic quantization stores the weights of the matrix multiplications (most
of the model) as 8-bit integers with one scale per output channel, instead of
32-bit floats. Activations stay in floating point. The file shrinks to about
a quarter, and CPU inference usually gets faster.

What this script does:
  1. Quantizes models/<model>/model.onnx -> models/<model>-int8/model.onnx
  2. Checks how closely int8 embeddings match fp32 ones (cosine similarity)
  3. Embeds every photo with the int8 model, so the normal index and eval
     steps work on it: make index eval MODEL=<model>-int8
  4. Times fp32 vs int8 in the production setting (ONNX Runtime, 2 threads)

Run it:  uv run --group ml python -m ml.quantize --model dinov2-small-ft-film
Output:  models/<model>-int8/ and evals/results/quantization.json
"""

from __future__ import annotations

import argparse
import json
import shutil
import time
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from data_pipeline.config import ROOT
from ml.datasets import SPLITS_CSV, read_splits
from ml.embedders import OnnxEmbedder

MODELS_DIR = ROOT / "models"
RESULTS = ROOT / "evals" / "results" / "quantization.json"


def quantize(src: Path, dst: Path) -> Path:
    from onnxruntime.quantization import QuantType, quantize_dynamic
    from onnxruntime.quantization.shape_inference import quant_pre_process

    dst.parent.mkdir(parents=True, exist_ok=True)
    prepared = dst.with_name("model.prep.onnx")
    try:  # graph clean-up and shape inference make quantization more complete
        quant_pre_process(str(src), str(prepared), skip_symbolic_shape=True)
        source = prepared
    except Exception:
        source = src
    quantize_dynamic(
        str(source),
        str(dst),
        weight_type=QuantType.QInt8,
        per_channel=True,
        op_types_to_quantize=["MatMul", "Gemm"],
    )
    prepared.unlink(missing_ok=True)
    return dst


def timing(model: Path, paths: Sequence[Path], threads: int = 2) -> dict:
    """Per photo, one at a time: decode + preprocess + model, like the API."""
    emb = OnnxEmbedder(model, threads=threads)
    emb.embed_paths(list(paths[:2]))  # warm-up
    times = []
    for p in paths:
        t = time.perf_counter()
        emb.embed_paths([p])
        times.append(1000 * (time.perf_counter() - t))
    return {
        "p50_ms": float(np.percentile(times, 50)),
        "p95_ms": float(np.percentile(times, 95)),
        "threads": threads,
        "n": len(paths),
    }


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--model", default="dinov2-small-ft-film")
    parser.add_argument("--timing-photos", type=int, default=60)
    args = parser.parse_args(argv)

    src_dir, dst_dir = MODELS_DIR / args.model, MODELS_DIR / f"{args.model}-int8"
    fp32, int8 = src_dir / "model.onnx", dst_dir / "model.onnx"
    quantize(fp32, int8)
    size = {"fp32_mb": fp32.stat().st_size / 1e6, "int8_mb": int8.stat().st_size / 1e6}
    print(f"Size: {size['fp32_mb']:.0f} MB -> {size['int8_mb']:.0f} MB")

    rows = read_splits(SPLITS_CSV)
    paths = [ROOT / r.path for r in rows]
    rng = np.random.default_rng(0)
    sample = [paths[i] for i in rng.choice(len(paths), 64, replace=False)]
    a = OnnxEmbedder(fp32).embed_paths(sample)
    b = OnnxEmbedder(int8).embed_paths(sample)
    cos = (a * b).sum(axis=1)
    agreement = {"min_cosine": float(cos.min()), "mean_cosine": float(cos.mean()), "n": len(sample)}
    print(f"fp32 vs int8 embeddings: mean cosine {cos.mean():.4f}, min {cos.min():.4f}")

    t0 = time.perf_counter()
    vectors = OnnxEmbedder(int8).embed_paths(paths)
    secs = time.perf_counter() - t0
    np.save(dst_dir / "embeddings.npy", vectors)
    np.save(dst_dir / "photo_ids.npy", np.array([r.photo_id for r in rows], dtype=np.int64))
    (dst_dir / "embed_info.json").write_text(
        json.dumps(
            {
                "model": f"{args.model}-int8",
                "model_id": f"int8 (dynamic, per-channel) of {args.model}",
                "dim": int(vectors.shape[1]),
                "photos": len(rows),
                "device": "cpu (onnxruntime)",
                "seconds": round(secs, 1),
            },
            indent=2,
        )
    )
    if (src_dir / "export_check.json").exists():
        shutil.copy2(src_dir / "export_check.json", dst_dir / "export_check.fp32.json")

    timing_sample = [paths[i] for i in rng.choice(len(paths), args.timing_photos, replace=False)]
    speed = {"fp32": timing(fp32, timing_sample), "int8": timing(int8, timing_sample)}
    print(
        f"2 threads, per photo: fp32 p50 {speed['fp32']['p50_ms']:.0f} ms -> "
        f"int8 p50 {speed['int8']['p50_ms']:.0f} ms"
    )
    RESULTS.write_text(
        json.dumps(
            {
                "model": args.model,
                "size": size,
                "agreement": agreement,
                "speed_onnx_2_threads": speed,
            },
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    main()
