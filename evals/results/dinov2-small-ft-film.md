## dinov2-small-ft-film · index dinov2-small-ft-film-20261129

778 places, 5562 reference photos indexed. Test: 431 site photos of held-out places (plus the same photos with a simulated film look), 201 photos of places not in the database, 0 real film frames.

| Metric | Site photos | Simulated film look | Real film frames |
|---|---|---|---|
| Recall@1 | 35.5% (31 to 40) | 28.5% (24 to 33) | - |
| Recall@5 | 49.9% (45 to 55) | 44.5% (40 to 49) | - |
| mAP@5 | 40.6% | 34.1% | - |
| Median distance error (km) | 4.9 | 10.1 | - |

Brackets: 95% confidence interval (bootstrap over test photos).

| City | Test photos | Recall@1 · site |
|---|---|---|
| Goa | 10 | 10.0% |
| Jaipur | 12 | 83.3% |
| Los Angeles | 143 | 35.0% |
| Mumbai | 63 | 55.6% |
| Seoul | 203 | 28.1% |

**Not a known spot** (threshold 0.464, chosen on val, calibrated for 80% right answers):
abstain precision 88.4%, unknown places caught 94.5%, wrong-but-confident 19.8%, known photos answered 24.4%, AUROC 0.624.

Calibration error on test (ECE): 0.046. Precision target chosen on val, checked on test:

| Target | Right answers (test) | Known photos answered | Unknown caught |
|---|---|---|---|
| 60% | 66.1% | 33.6% | 88.6% |
| 70% | 74.2% | 27.4% | 93.0% |
| 80% | 80.2% | 24.4% | 94.5% |
| 90% | 86.4% | 17.2% | 96.5% |

**Latency** (load + embed + search, one photo at a time, CPU): p50 44 ms, p95 75 ms.
