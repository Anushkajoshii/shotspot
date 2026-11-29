## dinov2-small · index dinov2-small-20261129

778 places, 5562 reference photos indexed. Test: 431 site photos of held-out places (plus the same photos with a simulated film look), 201 photos of places not in the database, 0 real film frames.

| Metric | Site photos | Simulated film look | Real film frames |
|---|---|---|---|
| Recall@1 | 32.0% (28 to 36) | 28.1% (24 to 32) | - |
| Recall@5 | 43.9% (39 to 48) | 40.1% (35 to 45) | - |
| mAP@5 | 36.4% | 32.4% | - |
| Median distance error (km) | 7.2 | 12.1 | - |

Brackets: 95% confidence interval (bootstrap over test photos).

| City | Test photos | Recall@1 · site |
|---|---|---|
| Goa | 10 | 0.0% |
| Jaipur | 12 | 83.3% |
| Los Angeles | 143 | 31.5% |
| Mumbai | 63 | 57.1% |
| Seoul | 203 | 23.2% |

**Not a known spot** (threshold 0.547, chosen on val, calibrated for 80% right answers):
abstain precision 89.0%, unknown places caught 95.5%, wrong-but-confident 17.7%, known photos answered 20.2%, AUROC 0.590.

Calibration error on test (ECE): 0.034. Precision target chosen on val, checked on test:

| Target | Right answers (test) | Known photos answered | Unknown caught |
|---|---|---|---|
| 60% | 63.3% | 30.9% | 83.6% |
| 70% | 73.1% | 26.0% | 91.0% |
| 80% | 82.3% | 20.2% | 95.5% |
| 90% | 87.1% | 15.3% | 98.0% |

**Latency** (load + embed + search, one photo at a time, CPU): p50 64 ms, p95 154 ms.
