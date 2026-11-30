## dinov2-small-ft-film-int8 · index dinov2-small-ft-film-int8-20261130

778 places, 5562 reference photos indexed. Test: 431 site photos of held-out places (plus the same photos with a simulated film look), 201 photos of places not in the database, 0 real film frames.

| Metric | Site photos | Simulated film look | Real film frames |
|---|---|---|---|
| Recall@1 | 34.1% (30 to 39) | 27.8% (24 to 32) | - |
| Recall@5 | 49.2% (45 to 54) | 42.9% (38 to 48) | - |
| mAP@5 | 39.5% | 33.3% | - |
| Median distance error (km) | 5.7 | 11.3 | - |

Brackets: 95% confidence interval (bootstrap over test photos).

| City | Test photos | Recall@1 · site |
|---|---|---|
| Goa | 10 | 10.0% |
| Jaipur | 12 | 75.0% |
| Los Angeles | 143 | 32.9% |
| Mumbai | 63 | 52.4% |
| Seoul | 203 | 28.1% |

**Not a known spot** (threshold 0.476, chosen on val, calibrated for 80% right answers):
abstain precision 88.8%, unknown places caught 93.5%, wrong-but-confident 21.9%, known photos answered 23.4%, AUROC 0.659.

Calibration error on test (ECE): 0.025. Precision target chosen on val, checked on test:

| Target | Right answers (test) | Known photos answered | Unknown caught |
|---|---|---|---|
| 60% | 65.9% | 32.5% | 88.1% |
| 70% | 73.2% | 29.0% | 91.5% |
| 80% | 78.1% | 23.4% | 93.5% |
| 90% | 87.2% | 16.7% | 97.0% |

**Latency** (load + embed + search, one photo at a time, CPU): p50 34 ms, p95 64 ms.
