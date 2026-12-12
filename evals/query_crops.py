"""Does looking at more of the photo help? (build plan M16 "multi-crop", ADR-034)

Today a photo is shrunk to 256 px on its short side and only the centre
224 x 224 square is embedded: a landscape photo loses about a third of its
width, and a spot at the side can be cut off. This embeds each query several
ways with the bundle's own ONNX model (as the API runs it), averages, and
searches the unchanged index:

- centre:  today
- flip:    centre + its mirror image
- three:   left, centre and right squares along the long side
- three+full: those, plus the whole photo squashed to a square

Chosen on dev (index photos, leave one photographer out), measured once on the
frozen test set, like evals/close_calls.py. The embedding cost per photo grows
with the number of views, which matters on a small CPU.

    uv run --group ml python -m evals.query_crops --bundle bundles/<version>
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from ml import preprocess as P

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "evals" / "results"
VARIANTS = ("centre", "flip", "full", "centre+full", "three", "three+full")
MAX_VIEWS = 2  # the free server takes about 1 s per view, so at most two
CACHE = ROOT / "build" / "query_crops"

log = logging.getLogger("query_crops")


def resized(img: Image.Image) -> Image.Image:
    w, h = img.size
    if w <= h:
        size = (P.RESIZE_SHORT_SIDE, int(P.RESIZE_SHORT_SIDE * h / w))
    else:
        size = (int(P.RESIZE_SHORT_SIDE * w / h), P.RESIZE_SHORT_SIDE)
    return img.resize(size, Image.Resampling.BICUBIC)


def square(img: Image.Image, where: float) -> Image.Image:
    """The CROP x CROP square at `where` (0 = start, 0.5 = centre, 1 = end) of
    the long side, centred on the short side."""
    w, h = img.size
    c = P.CROP
    if w >= h:
        left, top = round((w - c) * where), (h - c) // 2
    else:
        left, top = (w - c) // 2, round((h - c) * where)
    return img.crop((left, top, left + c, top + c))


def normalised(img: Image.Image) -> np.ndarray:
    arr = (np.asarray(img, dtype=np.float32) / 255.0 - P.MEAN) / P.STD
    return arr.transpose(2, 0, 1)


def views(img: Image.Image) -> dict[str, np.ndarray]:
    """Every view any variant needs, as model inputs."""
    r = resized(img)
    centre = square(r, 0.5)
    return {
        "centre": normalised(centre),
        "mirror": normalised(ImageOps.mirror(centre)),
        "start": normalised(square(r, 0.0)),
        "end": normalised(square(r, 1.0)),
        "full": normalised(img.resize((P.CROP, P.CROP), Image.Resampling.BICUBIC)),
    }


USES = {
    "centre": ("centre",),
    "flip": ("centre", "mirror"),
    "three": ("start", "centre", "end"),
    "three+full": ("start", "centre", "end", "full"),
    "full": ("full",),
    "centre+full": ("centre", "full"),
}


def unit(v: np.ndarray) -> np.ndarray:
    return v / (np.linalg.norm(v) + 1e-12)


def main(argv: list[str] | None = None) -> None:
    import onnxruntime as ort

    from evals.close_calls import queries
    from evals.mumbai_release import ranked_hits

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--bundle", type=Path, required=True)
    p.add_argument("--frozen", type=Path)
    p.add_argument(
        "--onnx",
        type=Path,
        help="embed queries with this model (e.g. an int8 copy); the index stays the bundle's",
    )
    a = p.parse_args(argv)
    model = json.loads((a.bundle / "manifest.json").read_text())["model"]
    V, keys, ids, _, qs = queries(a.bundle, model, a.frozen)
    onnx = a.onnx or a.bundle / "model.onnx"
    session = ort.InferenceSession(str(onnx), providers=["CPUExecutionProvider"])
    tag_model = "" if a.onnx is None else f"-{a.onnx.parent.name}"

    right = {v: {"dev": 0, "test": 0} for v in VARIANTS}
    n = {"dev": 0, "test": 0}
    agree = 0  # does our centre view match the index's own vector? (a sanity check)
    started = time.perf_counter()
    cache_file = CACHE / f"{a.bundle.name}{tag_model}.npz"
    cached = dict(np.load(cache_file)) if cache_file.exists() else {}
    names = ["centre", "mirror", "start", "end", "full"]
    fresh: dict[str, np.ndarray] = {}
    timed = 0
    for k, q in enumerate(qs):
        tag = f"{q.split}:{q.photo}"
        if tag in cached:
            out = cached[tag]
        else:
            with Image.open(q.path) as im:
                img = ImageOps.exif_transpose(im).convert("RGB")
            vs = views(img)
            out = session.run(None, {"pixel_values": np.stack([vs[m] for m in names])})[0]
            fresh[tag] = out
            timed += 1
        emb = {m: unit(out[i]) for i, m in enumerate(names)}
        agree += float(emb["centre"] @ unit(q.vector)) > 0.98
        n[q.split] += 1
        for variant, used in USES.items():
            vec = unit(np.mean([emb[m] for m in used], axis=0))
            hits = ranked_hits(V @ vec, keys, q.keep, ids)
            right[variant][q.split] += bool(hits) and hits[0].place_key == q.truth
        if k % 100 == 0:
            log.info("%d/%d", k, len(qs))
    per_view_ms = (time.perf_counter() - started) / max(timed, 1) / 5 * 1000 if timed else None
    if fresh:
        CACHE.mkdir(parents=True, exist_ok=True)
        np.savez(cache_file, **cached, **fresh)

    affordable = [v for v in VARIANTS if len(USES[v]) <= MAX_VIEWS]
    dev_best = max(affordable, key=lambda v: (right[v]["dev"], -len(USES[v])))
    out = {
        "bundle": a.bundle.name,
        "query_model": str(onnx.relative_to(ROOT)) if onnx.is_relative_to(ROOT) else str(onnx),
        "protocol": "variant chosen on dev (index photos, leave one photographer out), "
        "measured once on the frozen test set",
        "recall@1": {v: {s: right[v][s] / max(n[s], 1) for s in ("dev", "test")} for v in VARIANTS},
        "n": n,
        "chosen_on_dev": dev_best,
        "chosen_among": f"variants of at most {MAX_VIEWS} views",
        "views": {v: len(USES[v]) for v in VARIANTS},
        "ms_per_view_here": per_view_ms,
        "centre_matches_index_vector": agree / max(len(qs), 1),
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / f"query-crops-{a.bundle.name}{tag_model}.json").write_text(
        json.dumps(out, indent=2) + "\n"
    )
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
