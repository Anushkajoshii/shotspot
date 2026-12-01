## dinov2-base · index dinov2-base-20261201

778 places, 5562 reference photos indexed. Test: 431 site photos of held-out places (plus the same photos with a simulated film look), 201 photos of places not in the database, 0 real film frames.

| Metric | Site photos | Simulated film look | Real film frames |
|---|---|---|---|
| Recall@1 | 33.4% (29 to 38) | 29.7% (26 to 34) | - |
| Recall@5 | 46.4% (42 to 51) | 43.2% (38 to 48) | - |
| mAP@5 | 38.4% | 34.8% | - |
| Median distance error (km) | 0.5 | 4.5 | - |

Brackets: 95% confidence interval (bootstrap over test photos).

| City | Test photos | Recall@1 · site |
|---|---|---|
| Goa | 10 | 10.0% |
| Jaipur | 12 | 83.3% |
| Los Angeles | 143 | 32.9% |
| Mumbai | 63 | 57.1% |
| Unknown | 203 | 24.6% |

**Not a known spot** (threshold 0.535, chosen on val, calibrated for 80% right answers):
abstain precision 88.4%, unknown places caught 95.0%, wrong-but-confident 17.2%, known photos answered 20.6%, AUROC 0.631.

Calibration error on test (ECE): 0.048. Precision target chosen on val, checked on test:

| Target | Right answers (test) | Known photos answered | Unknown caught |
|---|---|---|---|
| 60% | 68.2% | 29.0% | 85.6% |
| 70% | 72.3% | 25.3% | 89.6% |
| 80% | 82.8% | 20.6% | 95.0% |
| 90% | 86.3% | 15.8% | 97.5% |
