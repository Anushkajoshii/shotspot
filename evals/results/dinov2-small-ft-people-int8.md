## dinov2-small-ft-people-int8 · index dinov2-small-ft-people-int8-20261207

880 places, 7237 reference photos indexed. Test: 439 site photos of held-out places (plus the same photos with a simulated film look), 256 photos of places not in the database, 0 real film frames.

| Metric | Site photos | Simulated film look | Real film frames |
|---|---|---|---|
| Recall@1 | 39.9% (35 to 44) | 34.2% (30 to 38) | - |
| Recall@5 | 54.2% (49 to 59) | 48.7% (44 to 53) | - |
| mAP@5 | 45.2% | 39.6% | - |
| Median distance error (km) | 4.9 | 8.8 | - |

Brackets: 95% confidence interval (bootstrap over test photos).

| City | Test photos | Recall@1 · site |
|---|---|---|
| Agra | 5 | 40.0% |
| Delhi | 88 | 53.4% |
| Goa | 17 | 23.5% |
| Hyderabad | 69 | 30.4% |
| Jaipur | 13 | 76.9% |
| Jodhpur | 4 | 50.0% |
| Los Angeles | 149 | 32.2% |
| Mumbai | 94 | 43.6% |

**Not a known spot** (threshold 0.452, chosen on val, calibrated for 80% right answers):
abstain precision 89.4%, unknown places caught 91.8%, wrong-but-confident 22.0%, known photos answered 29.4%, AUROC 0.604.

Calibration error on test (ECE): 0.051. Precision target chosen on val, checked on test:

| Target | Right answers (test) | Known photos answered | Unknown caught |
|---|---|---|---|
| 60% | 54.2% | 44.6% | 73.4% |
| 70% | 62.0% | 37.6% | 81.2% |
| 80% | 78.0% | 29.4% | 91.8% |
| 90% | 88.6% | 18.7% | 97.7% |

**Latency** (load + embed + search, one photo at a time, CPU): p50 46 ms, p95 60 ms.
