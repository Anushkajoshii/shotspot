## dinov2-small-ft-people-gldv2 · index dinov2-small-ft-people-gldv2-20261207

880 places, 7237 reference photos indexed. Test: 439 site photos of held-out places (plus the same photos with a simulated film look), 256 photos of places not in the database, 0 real film frames.

| Metric | Site photos | Simulated film look | Real film frames |
|---|---|---|---|
| Recall@1 | 40.8% (36 to 45) | 32.8% (28 to 37) | - |
| Recall@5 | 55.4% (51 to 60) | 47.2% (43 to 52) | - |
| mAP@5 | 46.2% | 38.3% | - |
| Median distance error (km) | 4.7 | 9.9 | - |

Brackets: 95% confidence interval (bootstrap over test photos).

| City | Test photos | Recall@1 · site |
|---|---|---|
| Agra | 5 | 40.0% |
| Delhi | 88 | 48.9% |
| Goa | 17 | 29.4% |
| Hyderabad | 69 | 36.2% |
| Jaipur | 13 | 76.9% |
| Jodhpur | 4 | 50.0% |
| Los Angeles | 149 | 33.6% |
| Mumbai | 94 | 44.7% |

**Not a known spot** (threshold 0.375, chosen on val, calibrated for 80% right answers):
abstain precision 87.5%, unknown places caught 89.5%, wrong-but-confident 25.5%, known photos answered 27.8%, AUROC 0.629.

Calibration error on test (ECE): 0.030. Precision target chosen on val, checked on test:

| Target | Right answers (test) | Known photos answered | Unknown caught |
|---|---|---|---|
| 60% | 56.7% | 44.0% | 76.2% |
| 70% | 65.6% | 33.5% | 84.8% |
| 80% | 74.5% | 27.8% | 89.5% |
| 90% | 86.0% | 23.7% | 96.1% |

**Latency** (load + embed + search, one photo at a time, CPU): p50 49 ms, p95 78 ms.
