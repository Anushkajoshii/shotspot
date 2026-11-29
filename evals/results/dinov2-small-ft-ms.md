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

**Not a known spot** (threshold 0.677, chosen on val):
abstain precision 94.5%, unknown places caught 65.2%, wrong-but-confident 58.0%, known photos answered 54.5%, AUROC 0.612.

**Latency** (load + embed + search, one photo at a time, CPU): p50 39 ms, p95 71 ms.
