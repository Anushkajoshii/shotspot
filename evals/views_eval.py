"""Do several views help with real-world photos? Measured, not assumed.

Testers uploaded film screenshots with black bars, skyline panoramas and
selfies, and ShotSpot said "not a known spot" to all of them. This compares
the old single centre view with ml/views.py (trim bars, then up to three
overlapping squares) on the same place-held-out val and test photos, in
three versions:

  photo    the test photo as it is
  frame    a film-style screenshot: graded, cut to 2.39:1, black bars added
  person   a tall phone photo with a person-shaped figure in front (a selfie)

For each mode the "not a known spot" calibrator is fitted on VAL and judged
on TEST, exactly like evals/run_eval.py, so precision stays honest.

Run it:  uv run python -m evals.views_eval --model dinov2-small-ft-film
Output:  evals/results/<model>-views.json and .md
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from data_pipeline.config import PROCESSED_DIR, ROOT
from data_pipeline.io import read_jsonl
from evals import metrics as M
from evals.film_look import apply_film_look, look_for
from evals.run_eval import RESULTS_DIR, unknown_half
from ml import calibrate as C
from ml.datasets import SPLITS_CSV, read_splits, stable_fraction
from ml.embed import embed_in_subprocess
from ml.index import Index
from ml.views import fuse, views

COORDS = C.place_coords(read_jsonl(PROCESSED_DIR / "places_merged.jsonl"))

CACHE = PROCESSED_DIR / "views_eval"
VARIANTS = ("photo", "frame", "person")
TARGET = 0.8


def make_variant(img: Image.Image, variant: str, key: str) -> Image.Image:
    img = img.convert("RGB")
    if variant == "photo":
        return img
    w, h = img.size
    if variant == "frame":
        seed = int(stable_fraction(key, salt="grain") * 2**31)
        graded = apply_film_look(img, look_for(key), seed)
        band = min(h, round(w / 2.39))
        top = (h - band) // 2
        scope = graded.crop((0, top, w, top + band))
        canvas = Image.new("RGB", (w, round(w * 9 / 16)), (0, 0, 0))  # 16:9 screen
        canvas.paste(scope, (0, (canvas.height - band) // 2))
        return canvas
    # person: a 3:4 phone photo with a figure covering the lower middle
    cw = min(w, round(h * 3 / 4))
    left = (w - cw) // 2
    photo = img.crop((left, 0, left + cw, h))
    d = ImageDraw.Draw(photo)
    pw, ph = photo.size
    shade = (40 + int(stable_fraction(key, salt="shirt") * 80),) * 3
    d.ellipse((pw * 0.36, ph * 0.38, pw * 0.64, ph * 0.62), fill=(150, 110, 90))  # head
    d.rounded_rectangle((pw * 0.2, ph * 0.58, pw * 0.8, ph * 1.05), radius=pw // 8, fill=shade)
    return photo


def _queries(split: str) -> list[tuple[int, str | None, Path]]:
    out = []
    for r in read_splits(SPLITS_CSV):
        if r.role != "query":
            continue
        if r.split == split:
            out.append((r.photo_id, r.place_key, ROOT / r.path))
        elif r.split == "unknown" and unknown_half(r.place_key) == split:
            out.append((r.photo_id, None, ROOT / r.path))
    return out


def _view_files(queries, variant: str, multi: bool) -> tuple[list[Path], list[int]]:
    """Write each query's views to disk; returns paths and the owner of each."""
    paths, owner = [], []
    for i, (pid, _, src) in enumerate(queries):
        with Image.open(src) as im:
            img = make_variant(im, variant, str(pid))
        vs = views(img) if multi else [img]
        for j, v in enumerate(vs):
            dest = CACHE / variant / ("multi" if multi else "single") / f"{pid}_{j}.jpg"
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                v.save(dest, quality=92)
            paths.append(dest)
            owner.append(i)
    return paths, owner


def _score(index: Index, model: str, queries, variant: str, multi: bool) -> dict:
    paths, owner = _view_files(queries, variant, multi)
    vecs, _ = embed_in_subprocess(model, paths)
    hits_per_view = index.search(vecs, k_photos=50)
    per_query: list[list] = [[] for _ in queries]
    for o, h in zip(owner, hits_per_view, strict=True):
        per_query[o].append(h)
    fused = [fuse(v) for v in per_query]
    feats, correct, known, top1, top5 = [], [], [], [], []
    for (_, truth, _), hits in zip(queries, fused, strict=True):
        feats.append(C.features(hits, coords=COORDS, same_site_km=C.SAME_SITE_KM))
        known.append(truth is not None)
        correct.append(bool(hits) and truth is not None and hits[0].place_key == truth)
        if truth is not None:
            keys = [h.place_key for h in hits[:5]]
            top1.append(float(keys[:1] == [truth]))
            top5.append(float(truth in keys))
    return {
        "x": np.array(feats),
        "y": np.array(correct),
        "k": np.array(known),
        "recall@1": float(np.mean(top1)),
        "recall@1_ci95": M.bootstrap_ci(top1),
        "recall@5": float(np.mean(top5)),
        "recall@5_ci95": M.bootstrap_ci(top5),
    }


def run(model: str) -> dict:
    index = Index.load(ROOT / "models" / model)
    val, test = _queries("val"), _queries("test")
    out: dict = {"model": model, "n_test": len(test), "n_val": len(val), "modes": {}}
    for variant in VARIANTS:
        for multi in (False, True):
            v = _score(index, model, val, variant, multi)
            t = _score(index, model, test, variant, multi)
            cal = C.fit(v["x"], v["y"])
            cal.threshold = C.threshold_for_precision(cal.proba(v["x"]), v["y"], TARGET)
            report = C.precision_coverage(cal.proba(t["x"]), t["y"], t["k"], cal.threshold)
            name = f"{variant}/{'views' if multi else 'centre'}"
            out["modes"][name] = {
                k: t[k] for k in ("recall@1", "recall@1_ci95", "recall@5", "recall@5_ci95")
            } | report
            print(name, {k: round(x, 3) for k, x in report.items()}, round(t["recall@5"], 3))
    return out


def to_markdown(r: dict) -> str:
    pct = lambda x: f"{100 * x:.1f}%"  # noqa: E731
    lines = [
        f"# Several views vs the centre square ({r['model']})",
        "",
        f"Place-held-out test: {r['n_test']} photos (known and unknown places). "
        "Calibrated on val for 80% right answers.",
        "",
        "| Photo type | Preprocessing | Recall@1 | Recall@5 | Right answers | "
        "Known answered correctly | Unknown caught |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, m in r["modes"].items():
        variant, mode = name.split("/")
        lines.append(
            f"| {variant} | {mode} | {pct(m['recall@1'])} | {pct(m['recall@5'])} | "
            f"{pct(m['precision'])} | {pct(m['known_answered_correctly'])} | "
            f"{pct(m['unknown_caught'])} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--model", default="dinov2-small-ft-film")
    args = parser.parse_args(argv)
    r = run(args.model)
    (RESULTS_DIR / f"{args.model}-views.json").write_text(json.dumps(r, indent=2) + "\n")
    (RESULTS_DIR / f"{args.model}-views.md").write_text(to_markdown(r))
    print(to_markdown(r))


if __name__ == "__main__":
    main()
