## dinov2-small-ft-people · index dinov2-small-ft-people-20261202

880 places, 7237 reference photos indexed. Test: 439 site photos of held-out places (plus the same photos with a simulated film look), 256 photos of places not in the database, 0 real film frames.

| Metric | Site photos | Simulated film look | Real film frames |
|---|---|---|---|
| Recall@1 | 40.1% (35 to 45) | 33.9% (29 to 38) | - |
| Recall@5 | 56.0% (51 to 61) | 50.1% (45 to 55) | - |
| mAP@5 | 45.9% | 39.6% | - |
| Median distance error (km) | 3.8 | 8.5 | - |

Brackets: 95% confidence interval (bootstrap over test photos).

| City | Test photos | Recall@1 · site |
|---|---|---|
| Agra | 5 | 40.0% |
| Delhi | 88 | 48.9% |
| Goa | 17 | 29.4% |
| Hyderabad | 69 | 33.3% |
| Jaipur | 13 | 76.9% |
| Jodhpur | 4 | 50.0% |
| Los Angeles | 149 | 32.2% |
| Mumbai | 94 | 45.7% |

**Not a known spot** (threshold 0.503, chosen on val, calibrated for 80% right answers):
abstain precision 88.4%, unknown places caught 92.6%, wrong-but-confident 18.4%, known photos answered 26.7%, AUROC 0.620.

Calibration error on test (ECE): 0.043. Precision target chosen on val, checked on test:

| Target | Right answers (test) | Known photos answered | Unknown caught |
|---|---|---|---|
| 60% | 58.8% | 41.7% | 77.7% |
| 70% | 70.7% | 33.9% | 86.3% |
| 80% | 81.6% | 26.7% | 92.6% |
| 90% | 89.3% | 21.9% | 97.3% |

**Latency** (load + embed + search, one photo at a time, CPU): p50 25 ms, p95 33 ms.
