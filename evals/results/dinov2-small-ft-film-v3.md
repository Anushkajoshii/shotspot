## dinov2-small-ft-film-v3 · index dinov2-small-ft-film-v3-20261201

871 places, 6786 reference photos indexed. Test: 424 site photos of held-out places (plus the same photos with a simulated film look), 248 photos of places not in the database, 0 real film frames.

| Metric | Site photos | Simulated film look | Real film frames |
|---|---|---|---|
| Recall@1 | 38.0% (33 to 43) | 31.4% (27 to 36) | - |
| Recall@5 | 54.5% (50 to 59) | 47.9% (43 to 53) | - |
| mAP@5 | 44.3% | 37.4% | - |
| Median distance error (km) | 4.9 | 10.9 | - |

Brackets: 95% confidence interval (bootstrap over test photos).

| City | Test photos | Recall@1 · site |
|---|---|---|
| Agra | 4 | 0.0% |
| Delhi | 83 | 44.6% |
| Goa | 17 | 17.6% |
| Hyderabad | 66 | 28.8% |
| Jaipur | 13 | 84.6% |
| Jodhpur | 4 | 25.0% |
| Los Angeles | 143 | 33.6% |
| Mumbai | 94 | 44.7% |

**Not a known spot** (threshold 0.382, chosen on val, calibrated for 80% right answers):
abstain precision 93.1%, unknown places caught 87.9%, wrong-but-confident 28.7%, known photos answered 34.9%, AUROC 0.631.

Calibration error on test (ECE): 0.058. Precision target chosen on val, checked on test:

| Target | Right answers (test) | Known photos answered | Unknown caught |
|---|---|---|---|
| 60% | 50.7% | 50.2% | 69.8% |
| 70% | 63.6% | 39.6% | 80.2% |
| 80% | 71.3% | 34.9% | 87.9% |
| 90% | 86.0% | 25.0% | 96.8% |

**Latency** (load + embed + search, one photo at a time, CPU): p50 27 ms, p95 35 ms.
