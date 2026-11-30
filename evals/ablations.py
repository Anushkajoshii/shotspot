"""Build the ablation report from saved evaluation results.

Each row is one step of the pipeline. Every number is read from
evals/results/<model>.json, so the report can't drift from the real results.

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
    ("+ keypoint re-ranking (not shipped, see ADR-017)", "dinov2-small-ft-film-rerank"),
    ("+ int8 quantised (ready, not shipped, see ADR-007)", "dinov2-small-ft-film-int8"),
]


def pct(x) -> str:
    return "-" if x is None or x != x else f"{100 * x:.1f}%"


def with_ci(block: dict, key: str) -> str:
    ci = block.get(f"{key}_ci95")
    val = pct(block.get(key))
    return f"{val} ({100 * ci[0]:.0f} to {100 * ci[1]:.0f})" if ci and val != "-" else val


def load(stem: str | None) -> dict | None:
    if not stem:
        return None
    path = RESULTS / f"{stem}.json"
    return json.loads(path.read_text()) if path.exists() else None


def build() -> str:
    results = [(label, load(stem)) for label, stem in STEPS]
    done = [(label, r) for label, r in results if r]
    first = done[0][1] if done else {}
    site_n = first.get("test_site", {}).get("n_known", "?")
    unknown_n = first.get("test_site", {}).get("n_unknown", "?")

    lines = [
        "# Ablation report",
        "",
        f"**Test set v2:** {site_n} photos of {first.get('test_site', {}).get('n_places', 125)} "
        f"held-out places (never used in training or for choosing settings), plus {unknown_n} "
        "photos of places not in the database. **Film look** is the same photos with a fixed "
        "simulated film treatment. Brackets show 95% confidence intervals (bootstrap over test "
        "photos): when two intervals overlap a lot, the difference may be chance.",
        "",
        "## Recognising known places",
        "",
        "| Step | Recall@1 · site | Recall@5 · site "
        "| Recall@1 · film look | Recall@5 · film look |",
        "|---|---|---|---|---|",
    ]
    for label, r in results:
        if not r:
            lines.append(f"| {label} | coming | | | |")
            continue
        s, f = r["test_site"], r.get("test_film_look", {})
        lines.append(
            f"| {label} | {with_ci(s, 'recall@1')} | {with_ci(s, 'recall@5')} | "
            f"{with_ci(f, 'recall@1')} | {with_ci(f, 'recall@5')} |"
        )

    calibrated = [(label, r) for label, r in done if r.get("calibration")]
    if calibrated:
        target = calibrated[0][1]["calibration"]["calibrator"]["target_precision"]
        lines += [
            "",
            f'## Saying "not a known spot" (calibrated for {100 * target:.0f}% right answers)',
            "",
            "Each model's answers are calibrated on val so that, when it answers, it should be "
            "right at least this often. The fair comparison is how much each model can answer "
            "while keeping that promise.",
            "",
            "| Step | Right answers (test) | Known photos answered correctly | Unknown caught "
            "| Calibration error |",
            "|---|---|---|---|---|",
        ]
        for label, r in calibrated:
            a, cal = r["abstain"], r["calibration"]
            lines.append(
                f"| {label} | {pct(a['precision'])} | {pct(a['known_answered_correctly'])} | "
                f"{pct(a['unknown_caught'])} | {cal['ece_test']:.3f} |"
            )
    raw = [(label, r.get("abstain_raw") or r["abstain"]) for label, r in done]
    lines += [
        "",
        "### Before calibration (one threshold on raw similarity)",
        "",
        "| Step | Unknown places caught | Wrong but confident | Known photos answered |",
        "|---|---|---|---|",
    ]
    for label, a in raw:
        lines.append(
            f"| {label} | {pct(a.get('unknown_caught'))} | {pct(a.get('wrong_but_confident'))} | "
            f"{pct(a.get('known_answered'))} |"
        )

    cities = sorted({c for _, r in done for c in r["test_site"].get("recall@1_by_city", {})})
    if cities:
        lines += [
            "",
            "## Recall@1 by city (site photos)",
            "",
            "| Step | " + " | ".join(cities) + " |",
            "|---|" + "---|" * len(cities),
        ]
        for label, r in done:
            by = r["test_site"].get("recall@1_by_city", {})
            lines.append(
                f"| {label} | "
                + " | ".join(
                    f"{pct(by[c]['recall@1'])} (n={by[c]['n']})" if c in by else "-" for c in cities
                )
                + " |"
            )

    lines += [
        "",
        "## Latency (load + embed + search, one photo at a time, CPU)",
        "",
        "| Step | p50 | p95 |",
        "|---|---|---|",
    ]
    for label, r in done:
        lat = r.get("latency", {})
        if r.get("latency_rerank"):
            extra = r["latency_rerank"]["per_query_ms_refs_precomputed"]
            lines.append(f"| {label} | + {extra:.0f} ms on 2 vCPU | (reference keypoints stored) |")
        if lat:
            lines.append(
                f"| {label} | {lat['latency_p50_ms']:.0f} ms | {lat['latency_p95_ms']:.0f} ms |"
            )
    quant = RESULTS / "quantization.json"
    if quant.exists():
        q = json.loads(quant.read_text())
        prod = q.get("production_image_2_cpus", {})
        if prod:
            f32, i8 = prod["fp32"], prod["int8"]
            lines += [
                "",
                "## int8 vs fp32 in the production image (2 CPUs)",
                "",
                "| | fp32 | int8 |",
                "|---|---|---|",
                f"| Time per photo, p50 / p95 | {f32['p50_ms']} / {f32['p95_ms']} ms "
                f"| {i8['p50_ms']} / {i8['p95_ms']} ms |",
                f"| Memory in use | {f32['memory_mb']} MB | {i8['memory_mb']} MB |",
                f"| Model bundle | {f32['bundle_mb']} MB | {i8['bundle_mb']} MB |",
                f"| fp32 vs int8 embeddings, mean cosine | | {q['agreement']['mean_cosine']:.3f} |",
                "",
                f"Decision: {q.get('decision', '')}.",
            ]
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    md = build()
    (RESULTS / "ablation.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
