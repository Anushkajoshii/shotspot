"""Smoke evaluation: a quick quality gate that runs on every pull request.

A fixed set of 60 Mumbai photos from the frozen Mumbai test set (the model
never trained on them), one or two per spot (ADR-024). Labels live in git
(evals/smoke/labels.csv); the photos live in the private model store.

Each photo is scored with the exact code path the API uses (preprocessing,
ONNX model, index, calibration) against the bundle named in
api/BUNDLE_VERSION. The production index contains every photo, so each smoke
photo is searched with itself, its photographer's other photos and its
near-duplicates left out (the `exclude` column): the spot's other photos stay,
so it behaves like a new visitor's photo of a known spot.

The gate fails if Recall@5 drops more than 3 points below the committed
baseline (evals/smoke/baseline.json). A PR that changes the model on purpose
updates the baseline in the same PR, so the change is visible in review.

    make smoke-check        # what CI runs
    make smoke-baseline     # record the current numbers as the baseline
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from data_pipeline.config import ROOT

SMOKE_DIR = ROOT / "evals" / "smoke"
LABELS = SMOKE_DIR / "labels.csv"
BASELINE = SMOKE_DIR / "baseline.json"
SIZE = 60
MAX_DROP = 0.03  # Recall@5 may not fall more than 3 points below the baseline


def make_set(out_dir: Path, bundle: Path, size: int = SIZE) -> list[dict]:
    """Pick `size` Mumbai test photos, spread over spots, deterministically."""
    from evals.mumbai_eval import bucket
    from evals.mumbai_labels import WORK
    from evals.mumbai_release import FROZEN, authors, known_queries, local_paths
    from ml.datasets import DHASH_NEAR_DUPLICATE_BITS, dhash
    from ml.index import Index

    index = Index.load(bundle)
    who, paths = authors(), local_paths()
    refs = json.loads((WORK / "refs.json").read_text())
    at = {f"{r['ref_id']}@{r['place_key']}": r for r in refs}
    cands = [q for q in known_queries(FROZEN)
             if q["split"] == "test" and q["id"].startswith("c")]  # fmt: skip
    cands.sort(key=lambda q: bucket(q["id"], "smoke-mumbai"))
    # Round-robin over spots, so no one spot fills the set.
    by_spot: dict[str, list[dict]] = {}
    for q in cands:
        by_spot.setdefault(q["truth"], []).append(q)
    picked, i = [], 0
    while len(picked) < size and any(i < len(v) for v in by_spot.values()):
        for spot in sorted(by_spot):
            if i < len(by_spot[spot]) and len(picked) < size:
                picked.append(by_spot[spot][i])
        i += 1
    out_dir.mkdir(parents=True, exist_ok=True)
    labels = []
    for q in picked:
        r = at[q["id"]]
        pid = r["ref_id"][1:]
        h = dhash(ROOT / r["path"])
        exclude = []
        for p, key in zip(index.photo_ids, index.place_keys, strict=True):
            if str(p) == pid:
                continue
            same_author = who.get(str(p)) is not None and who.get(str(p)) == who.get(pid)
            near = (
                key == q["truth"]
                and str(p) in paths
                and paths[str(p)].exists()
                and ((dhash(paths[str(p)]) ^ h).bit_count() <= DHASH_NEAR_DUPLICATE_BITS)
            )
            if same_author or near:
                exclude.append(str(p))
        shutil.copy2(ROOT / r["path"], out_dir / f"{pid}.jpg")
        labels.append({"photo_id": pid, "place_key": q["truth"], "city": "Mumbai",
                       "exclude": " ".join(exclude)})  # fmt: skip
    return labels


def _id(p: str) -> int | str:
    return int(p) if p.isdigit() else p


def read_labels() -> list[dict]:
    with LABELS.open(newline="") as fh:
        return [
            {
                **r,
                "photo_id": int(r["photo_id"]),
                "exclude": {_id(p) for p in (r.get("exclude") or "").split()},
            }
            for r in csv.DictReader(fh)
        ]


def score(bundle_dir: Path, images_dir: Path, labels: Sequence[dict]) -> dict:
    """Recall@1/5 and calibrated answers, leave-one-out, through the API's own code:
    for the photos, and for film-look copies of them (evals/film_look.py), which
    stand in for film frames in CI (build plan M14)."""
    from api.recognise import Recogniser
    from evals.film_look import apply_film_look, look_for
    from ml.datasets import stable_fraction
    from ml.preprocess import open_image

    r = Recogniser.from_bundle(bundle_dir, threads=2)
    runs: dict[str, list[tuple[bool, bool, bool, str]]] = {"photo": [], "film_look": []}
    for lab in labels:
        img = open_image((images_dir / f"{lab['photo_id']}.jpg").read_bytes())
        pid = str(lab["photo_id"])
        seed = int(stable_fraction(pid, salt="grain") * 2**31)
        for name, im in (("photo", img), ("film_look", apply_film_look(img, look_for(pid), seed))):
            hits = r.index.search(
                r.embed([im]), exclude_photo_ids={lab["photo_id"], *lab.get("exclude", ())}
            )[0]
            ranked = [h.place_key for h in hits]
            top1 = bool(ranked) and ranked[0] == lab["place_key"]
            answered = r.confidence(hits) >= r.threshold
            runs[name].append((top1, lab["place_key"] in ranked[:5], answered, lab["city"]))

    def numbers(rows: list[tuple[bool, bool, bool, str]]) -> dict:
        n, said = len(rows), [x for x in rows if x[2]]
        return {
            "recall@1": sum(x[0] for x in rows) / n,
            "recall@5": sum(x[1] for x in rows) / n,
            "answered": len(said) / n,
            "right_answers": sum(x[0] for x in said) / len(said) if said else None,
        }

    per_city: dict[str, list[int]] = {}
    for top1, _, _, city in runs["photo"]:
        per_city.setdefault(city, []).append(int(top1))
    return {
        "bundle": bundle_dir.name,
        "n": len(labels),
        **numbers(runs["photo"]),
        "recall@1_by_city": {c: sum(v) / len(v) for c, v in sorted(per_city.items())},
        "film_look": numbers(runs["film_look"]),
    }


def check(result: dict, baseline: dict, max_drop: float = MAX_DROP) -> tuple[bool, str]:
    """Pass unless Recall@5 fell more than max_drop below the baseline, on the
    photos or on their film-look copies (once the baseline has those)."""
    pct = lambda x: "-" if x is None else f"{100 * x:.1f}%"  # noqa: E731
    floor = baseline["recall@5"] - max_drop
    ok_photo = result["recall@5"] >= floor - 1e-9
    base_film, film = baseline.get("film_look"), result.get("film_look")
    film_floor = base_film["recall@5"] - max_drop if base_film else None
    ok_film = not (base_film and film) or film["recall@5"] >= film_floor - 1e-9
    ok = ok_photo and ok_film
    lines = [
        f"### Smoke eval: {'passed ✅' if ok else 'FAILED ❌'}",
        "",
        f"{result['n']} held-out photos, bundle `{result['bundle']}` "
        f"(baseline `{baseline['bundle']}`).",
        "",
        "| | Baseline | This PR |",
        "|---|---|---|",
        f"| Recall@5 (gate: at least {pct(floor)}) | {pct(baseline['recall@5'])} "
        f"| {pct(result['recall@5'])} |",
        f"| Recall@1 | {pct(baseline['recall@1'])} | {pct(result['recall@1'])} |",
        f"| Answered | {pct(baseline['answered'])} | {pct(result['answered'])} |",
        f"| Right answers | {pct(baseline['right_answers'])} | {pct(result['right_answers'])} |",
    ]
    if film:
        gate = f" (gate: at least {pct(film_floor)})" if film_floor is not None else ""
        lines += [
            f"| Film look: Recall@5{gate} | {pct((base_film or {}).get('recall@5'))} "
            f"| {pct(film['recall@5'])} |",
            f"| Film look: Recall@1 | {pct((base_film or {}).get('recall@1'))} "
            f"| {pct(film['recall@1'])} |",
        ]
    if not ok:
        what = "photos" if not ok_photo else "film-look copies"
        lines += [
            "",
            f"Recall@5 on the {what} dropped by more than {100 * max_drop:.0f} points. If this "
            "is intended, run `make smoke-baseline` and commit the new baseline in this PR.",
        ]
    return ok, "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make-set", help="pick the smoke photos and write labels.csv")
    m.add_argument("--out", type=Path, default=ROOT / "build" / "smoke")
    m.add_argument("--bundle", type=Path, required=True, help="the index to leave photos out of")
    for name in ("check", "baseline"):
        s = sub.add_parser(name)
        s.add_argument("--bundle", type=Path, required=True)
        s.add_argument("--images", type=Path, default=ROOT / "build" / "smoke")
    args = parser.parse_args(argv)

    if args.cmd == "make-set":
        labels = make_set(args.out, args.bundle)
        SMOKE_DIR.mkdir(parents=True, exist_ok=True)
        with LABELS.open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["photo_id", "place_key", "city", "exclude"])
            w.writeheader()
            w.writerows(labels)
        print(f"Smoke set: {len(labels)} photos -> {args.out} (labels in {LABELS})")
        return

    result = score(args.bundle, args.images, read_labels())
    if args.cmd == "baseline":
        BASELINE.write_text(json.dumps(result, indent=2) + "\n")
        print(f"Baseline recorded: Recall@5 {100 * result['recall@5']:.1f}%")
        return
    ok, report = check(result, json.loads(BASELINE.read_text()))
    print(report)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a") as fh:
            fh.write(report + "\n")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    np.seterr(all="ignore")
    main()
