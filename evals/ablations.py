"""Build the ablation table from saved evaluation results.

Each row is one step of the pipeline. The numbers are read from
evals/results/<model>.json, so the table can't drift from the real results.

Run it:  uv run python -m evals.ablations
Output:  evals/results/ablation.md
"""

from __future__ import annotations

import json

from data_pipeline.config import ROOT

RESULTS = ROOT / "evals" / "results"

# (label, results file stem) in pipeline order. Missing files show as "coming".
STEPS = [
    ("Off-the-shelf DINOv2-small", "dinov2-small"),
    ("+ fine-tuned (Multi-Similarity)", "dinov2-small-ft-ms"),
    ("+ film-look augmentations", "dinov2-small-ft-film"),
    ("+ keypoint re-ranking", None),
    ("+ int8 quantised", None),
]


def pct(x) -> str:
    return "-" if x is None or x != x else f"{100 * x:.1f}%"


def row(label: str, stem: str | None) -> str:
    path = RESULTS / f"{stem}.json" if stem else None
    if not path or not path.exists():
        return f"| {label} | coming | | | | |"
    r = json.loads(path.read_text())
    s, f, a = r["test_site"], r.get("test_film_look", {}), r["abstain"]
    return (
        f"| {label} | {pct(s.get('recall@1'))} | {pct(s.get('recall@5'))} | "
        f"{pct(f.get('recall@1'))} | {pct(f.get('recall@5'))} | {pct(a.get('abstain_precision'))} |"
    )


def build() -> str:
    first = next(
        (RESULTS / f"{s}.json" for _, s in STEPS if s and (RESULTS / f"{s}.json").exists()), None
    )
    n = json.loads(first.read_text())["test_site"].get("n_known", "?") if first else "?"
    lines = [
        "# Ablation",
        "",
        f"Held-out test set: {n} site photos of places the model never trained on. "
        '"Film look" is the same photos with a fixed simulated film treatment.',
        "",
        "| Step | Recall@1 · site | Recall@5 · site | Recall@1 · film look "
        "| Recall@5 · film look | Abstain precision |",
        "|---|---|---|---|---|---|",
        *[row(label, stem) for label, stem in STEPS],
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    md = build()
    (RESULTS / "ablation.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
