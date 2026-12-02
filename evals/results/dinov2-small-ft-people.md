## dinov2-small-ft-people · index dinov2-small-ft-people-20261201

871 places, 6786 reference photos indexed. Test: 424 site photos of held-out places (plus the same photos with a simulated film look), 248 photos of places not in the database, 0 real film frames.

| Metric | Site photos | Simulated film look | Real film frames |
|---|---|---|---|
| Recall@1 | 40.3% (36 to 45) | 34.2% (30 to 39) | - |
| Recall@5 | 55.4% (51 to 60) | 50.9% (46 to 56) | - |
| mAP@5 | 45.8% | 39.9% | - |
| Median distance error (km) | 3.5 | 7.9 | - |

Brackets: 95% confidence interval (bootstrap over test photos).

| City | Test photos | Recall@1 · site |
|---|---|---|
| Agra | 4 | 0.0% |
| Delhi | 83 | 51.8% |
| Goa | 17 | 29.4% |
| Hyderabad | 66 | 28.8% |
| Jaipur | 13 | 76.9% |
| Jodhpur | 4 | 50.0% |
| Los Angeles | 143 | 34.3% |
| Mumbai | 94 | 45.7% |

**Not a known spot** (threshold 0.505, chosen on val, calibrated for 80% right answers):
abstain precision 88.5%, unknown places caught 94.0%, wrong-but-confident 16.8%, known photos answered 27.4%, AUROC 0.642.

Calibration error on test (ECE): 0.043. Precision target chosen on val, checked on test:

| Target | Right answers (test) | Known photos answered | Unknown caught |
|---|---|---|---|
| 60% | 61.5% | 41.3% | 79.4% |
| 70% | 72.0% | 34.4% | 88.3% |
| 80% | 83.2% | 27.4% | 94.0% |
| 90% | 90.8% | 22.2% | 98.4% |

**Latency** (load + embed + search, one photo at a time, CPU): p50 24 ms, p95 32 ms.
