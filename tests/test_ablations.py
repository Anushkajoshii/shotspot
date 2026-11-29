import json

from evals import ablations


def result(r1, r5):
    block = {
        "n_known": 10,
        "n_unknown": 5,
        "n_places": 4,
        "recall@1": r1,
        "recall@1_ci95": [r1 - 0.1, r1 + 0.1],
        "recall@5": r5,
        "recall@5_ci95": [r5 - 0.1, r5 + 0.1],
        "recall@1_by_city": {"Mumbai": {"n": 6, "recall@1": r1}},
    }
    return {
        "test_site": block,
        "test_film_look": block,
        "abstain": {
            "unknown_caught": 0.5,
            "wrong_but_confident": 0.4,
            "known_answered": 0.6,
            "auroc_known_vs_unknown": 0.7,
        },
        "latency": {"latency_p50_ms": 40.0, "latency_p95_ms": 60.0},
    }


def test_report_reads_results_and_marks_missing_steps(tmp_path, monkeypatch):
    monkeypatch.setattr(ablations, "RESULTS", tmp_path)
    (tmp_path / "dinov2-small.json").write_text(json.dumps(result(0.32, 0.44)))
    (tmp_path / "dinov2-small-ft-film.json").write_text(json.dumps(result(0.355, 0.5)))
    md = ablations.build()
    assert "| Off-the-shelf DINOv2-small | 32.0% (22 to 42) | 44.0% (34 to 54)" in md
    assert "| + fine-tuned (Multi-Similarity) | coming |" in md  # file missing
    assert "Mumbai" in md and "40 ms" in md
    assert "10 photos of 4 held-out places" in md
