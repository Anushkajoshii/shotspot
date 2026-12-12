"""Promote a model bundle to production, only if it passes the full evaluation.

    make promote BUNDLE=bundles/<version>

1. FULL EVAL GATE: the bundle must have test-set results: its Mumbai release
   evaluation (evals/results/release-<version>.json, `make release-eval`), or
   for older bundles evals/results/<model>.json from run_eval.py:
     - Recall@5 at most 3 points below the current production model's;
     - right answers at least the calibration promise minus 3 points.
2. SMOKE GATE: the bundle itself passes the CI smoke eval.
3. Only then: register the bundle in the MLflow model registry (DagsHub) with
   its metrics, point the "production" alias at it, and write
   api/BUNDLE_VERSION. Open a PR with that change; merging it deploys.

Nothing is registered or changed if a gate fails.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from data_pipeline.config import ROOT

RESULTS = ROOT / "evals" / "results"
VERSION_FILE = ROOT / "api" / "BUNDLE_VERSION"
REGISTERED_MODEL = "shotspot-recognition"
MAX_RECALL_DROP = 0.03
PRECISION_SLACK = 0.03


def eval_results(bundle: Path) -> tuple[dict, dict]:
    manifest = json.loads((bundle / "manifest.json").read_text())
    # A Mumbai release is judged by its own evaluation (evals/mumbai_release.py).
    release = RESULTS / f"release-{manifest.get('version', '')}.json"
    if release.exists():
        return manifest, json.loads(release.read_text())
    model = manifest.get("model", "")
    path = RESULTS / f"{model}.json"
    if not path.exists():
        raise SystemExit(f"No full evaluation for model '{model}'. Run: make eval MODEL={model}")
    return manifest, json.loads(path.read_text())


def full_eval_gate(candidate: dict, production: dict | None) -> tuple[bool, list[str]]:
    """Pure check, so it can be tested: (passed, reasons)."""
    reasons, ok = [], True
    r5 = candidate["test_site"]["recall@5"]
    if production:
        floor = production["test_site"]["recall@5"] - MAX_RECALL_DROP
        if r5 < floor:
            ok = False
            reasons.append(f"Recall@5 {r5:.1%} is below the production floor {floor:.1%}")
        else:
            reasons.append(f"Recall@5 {r5:.1%} >= floor {floor:.1%}")
    cal = candidate.get("calibration")
    if not cal:
        ok = False
        reasons.append("No calibration in the evaluation results")
    else:
        target = cal["calibrator"]["target_precision"]
        got = candidate["abstain"]["precision"]
        if got < target - PRECISION_SLACK:
            ok = False
            reasons.append(f"Right answers {got:.1%} miss the {target:.0%} promise by > 3 points")
        else:
            reasons.append(f"Right answers {got:.1%} (promise {target:.0%})")
    # Photos and film frames are judged apart (build plan M14): neither may
    # fall more than 3 points of Recall@5 below production.
    for name, label in (("film_look", "Film-look"), ("film_frames", "Real film frames")):
        cand = (candidate.get("conditions") or {}).get(name) or {}
        prod = ((production or {}).get("conditions") or {}).get(name) or {}
        if not (cand.get("gated") and prod.get("gated")):
            if cand.get("n"):
                r5, n = cand["recall@5"], cand["n"]
                reasons.append(f"{label}: Recall@5 {r5:.1%} on {n} (not gated)")
            continue
        floor, r5 = prod["recall@5"] - MAX_RECALL_DROP, cand["recall@5"]
        if r5 < floor - 1e-9:
            ok = False
            reasons.append(f"{label} Recall@5 {r5:.1%} is below the floor {floor:.1%}")
        else:
            reasons.append(f"{label} Recall@5 {r5:.1%} >= floor {floor:.1%}")
    return ok, reasons


def register(bundle: Path, manifest: dict, results: dict) -> str:
    import mlflow
    from mlflow import MlflowClient

    uri = os.environ.get("MLFLOW_TRACKING_URI")
    if not uri:
        raise SystemExit("Set MLFLOW_TRACKING_URI (DagsHub) in .env to use the model registry.")
    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment("shotspot-releases")
    with mlflow.start_run(run_name=f"promote {manifest['version']}") as run:
        mlflow.log_params(
            {
                "bundle": manifest["version"],
                "model": manifest.get("model"),
                "places_indexed": manifest.get("places_indexed"),
                "index": manifest.get("index"),
            }
        )
        s, a = results["test_site"], results["abstain"]
        mlflow.log_metrics(
            {
                "recall_at_1": s["recall@1"],
                "recall_at_5": s["recall@5"],
                "right_answers": a["precision"],
                "unknown_caught": a["unknown_caught"],
            }
        )
        mlflow.log_dict(manifest, "bundle/manifest.json")
        mlflow.log_dict(results, "bundle/eval_results.json")
    # MLflow 3's register_model() only accepts its own logged-model format; the
    # lower-level API registers any source, which suits a model bundle.
    client = MlflowClient()
    try:
        client.get_registered_model(REGISTERED_MODEL)
    except mlflow.exceptions.MlflowException:
        client.create_registered_model(
            REGISTERED_MODEL, description="ShotSpot place-recognition bundles (model + index)"
        )
    version = client.create_model_version(
        REGISTERED_MODEL,
        source=f"{run.info.artifact_uri}/bundle",
        run_id=run.info.run_id,
        description=f"Bundle {manifest['version']}; stored in the private bundles bucket",
    )
    client.set_registered_model_alias(REGISTERED_MODEL, "production", version.version)
    client.set_model_version_tag(REGISTERED_MODEL, version.version, "bundle", manifest["version"])
    return str(version.version)


def main(argv: Sequence[str] | None = None) -> None:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument(
        "--skip-smoke", action="store_true", help="only for registering the live bundle"
    )
    args = parser.parse_args(argv)

    manifest, candidate = eval_results(args.bundle)
    prod_bundle = ROOT / "bundles" / VERSION_FILE.read_text().strip()
    production = None
    if prod_bundle.exists() and prod_bundle.resolve() != args.bundle.resolve():
        production = eval_results(prod_bundle)[1]
    ok, reasons = full_eval_gate(candidate, production)
    print("Full evaluation gate:", "passed" if ok else "FAILED")
    for r in reasons:
        print("  -", r)
    if not ok:
        sys.exit(1)

    if not args.skip_smoke:
        from evals import smoke

        result = smoke.score(args.bundle, ROOT / "build" / "smoke", smoke.read_labels())
        passed, report = smoke.check(result, json.loads(smoke.BASELINE.read_text()))
        print(report)
        if not passed:
            sys.exit(1)

    version = register(args.bundle, manifest, candidate)
    VERSION_FILE.write_text(manifest["version"] + "\n")
    print(
        f"Registered {REGISTERED_MODEL} v{version} (alias: production) and set api/BUNDLE_VERSION "
        f"to {manifest['version']}. Open a PR; merging it deploys."
    )


if __name__ == "__main__":
    main()
