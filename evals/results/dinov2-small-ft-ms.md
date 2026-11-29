## dinov2-small-ft-ms · index dinov2-small-ft-ms-20261129

778 places, 5562 reference photos indexed. Test: 431 site photos of held-out places (plus the same photos with a simulated film look), 201 photos of places not in the database, 0 real film frames.

| Metric | Site photos | Simulated film look | Real film frames |
|---|---|---|---|
| Recall@1 | 33.9% (29 to 39) | 27.8% (23 to 32) | - |
| Recall@5 | 47.8% (43 to 53) | 43.4% (39 to 48) | - |
| mAP@5 | 38.8% | 33.7% | - |
| Median distance error (km) | 5.0 | 10.9 | - |

Brackets: 95% confidence interval (bootstrap over test photos).

| City | Test photos | Recall@1 · site |
|---|---|---|
| Goa | 10 | 0.0% |
| Jaipur | 12 | 75.0% |
| Los Angeles | 143 | 35.0% |
| Mumbai | 63 | 55.6% |
| Seoul | 203 | 25.6% |

**Not a known spot** (threshold 0.451, chosen on val, calibrated for 80% right answers):
abstain precision 88.4%, unknown places caught 92.5%, wrong-but-confident 25.2%, known photos answered 23.2%, AUROC 0.639.

Calibration error on test (ECE): 0.038. Precision target chosen on val, checked on test:

| Target | Right answers (test) | Known photos answered | Unknown caught |
|---|---|---|---|
| 60% | 63.7% | 34.1% | 88.1% |
| 70% | 74.6% | 25.5% | 92.0% |
| 80% | 74.8% | 23.2% | 92.5% |
| 90% | 87.5% | 17.2% | 97.0% |

**Latency** (load + embed + search, one photo at a time, CPU): p50 41 ms, p95 63 ms.
