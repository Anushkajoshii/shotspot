"""Embed every photo in the splits file with one model.

Run it:  uv run python -m ml.embed --model dinov2-small
Output:  models/<model>/embeddings.npy and photo_ids.npy (same row order)
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from data_pipeline.config import ROOT
from ml.datasets import SPLITS_CSV, read_splits
from ml.embedders import load_embedder

log = logging.getLogger(__name__)
MODELS_DIR = ROOT / "models"


def run(model_name: str, splits_csv: Path = SPLITS_CSV, batch_size: int = 32) -> Path:
    rows = read_splits(splits_csv)
    embedder = load_embedder(model_name)
    out_dir = MODELS_DIR / model_name
    out_dir.mkdir(parents=True, exist_ok=True)

    paths = [ROOT / r.path for r in rows]
    log.info(
        "Embedding %d photos with %s on %s",
        len(paths),
        model_name,
        getattr(embedder, "device", "?"),
    )
    start = time.perf_counter()
    vectors = embedder.embed_paths(paths, batch_size=batch_size)
    seconds = time.perf_counter() - start

    np.save(out_dir / "embeddings.npy", vectors)
    np.save(out_dir / "photo_ids.npy", np.array([r.photo_id for r in rows], dtype=np.int64))
    (out_dir / "embed_info.json").write_text(
        json.dumps(
            {
                "model": model_name,
                "model_id": getattr(embedder, "model_id", model_name),
                "dim": int(vectors.shape[1]),
                "photos": len(rows),
                "device": getattr(embedder, "device", "?"),
                "seconds": round(seconds, 1),
                "ms_per_image": round(1000 * seconds / max(len(rows), 1), 1),
            },
            indent=2,
        )
    )
    log.info("Done in %.0fs (%.0f ms/image)", seconds, 1000 * seconds / max(len(rows), 1))
    return out_dir


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--model", default="dinov2-small")
    parser.add_argument("--batch-size", type=int, default=32)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print("Saved to", run(args.model, batch_size=args.batch_size))


# --- Embedding in a separate process --------------------------------------
# PyTorch and FAISS each bundle their own OpenMP library on macOS, and loading
# both in one process crashes. Code that needs FAISS (evaluation, search) asks
# this helper to embed in a child process instead of importing PyTorch itself.


def embed_files_cli(argv: Sequence[str]) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--list", type=Path, required=True, help="text file, one path per line")
    parser.add_argument("--out", type=Path, required=True, help="where to save the .npy")
    parser.add_argument("--device", default=None)
    parser.add_argument("--time-each", action="store_true", help="embed one at a time, timed")
    args = parser.parse_args(argv)

    from ml.embedders import EMBEDDERS, DinoV2Embedder

    embedder = DinoV2Embedder(EMBEDDERS[args.model], device=args.device)
    paths = [Path(line) for line in args.list.read_text().splitlines() if line.strip()]
    if args.time_each:
        embedder.embed_paths(paths[:2])  # warm-up
        vecs, times = [], []
        for p in paths:
            t0 = time.perf_counter()
            vecs.append(embedder.embed_paths([p]))
            times.append(1000 * (time.perf_counter() - t0))
        vectors = np.concatenate(vecs) if vecs else np.zeros((0, embedder.dim), np.float32)
        args.out.with_suffix(".times.json").write_text(json.dumps(times))
    else:
        vectors = embedder.embed_paths(paths)
    np.save(args.out, vectors)


def embed_in_subprocess(
    model: str, paths: Sequence[Path], device: str | None = None, time_each: bool = False
) -> tuple[np.ndarray, list[float] | None]:
    """Embed images in a child process. Returns (vectors, per-image ms or None)."""
    import subprocess
    import tempfile

    if not paths:
        return np.zeros((0, 0), np.float32), [] if time_each else None
    with tempfile.TemporaryDirectory() as tmp:
        lst, out = Path(tmp) / "paths.txt", Path(tmp) / "vecs.npy"
        lst.write_text("\n".join(str(p) for p in paths))
        cmd = [
            sys.executable,
            "-m",
            "ml.embed",
            "files",
            "--model",
            model,
            "--list",
            str(lst),
            "--out",
            str(out),
        ]
        if device:
            cmd += ["--device", device]
        if time_each:
            cmd.append("--time-each")
        subprocess.run(cmd, check=True, cwd=ROOT)
        vectors = np.load(out)
        times = json.loads(out.with_suffix(".times.json").read_text()) if time_each else None
    return vectors, times


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "files":
        embed_files_cli(sys.argv[2:])
    else:
        main()
