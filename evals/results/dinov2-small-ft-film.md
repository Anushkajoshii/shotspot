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

**Not a known spot** (threshold 0.691, chosen on val):
abstain precision 89.9%, unknown places caught 70.1%, wrong-but-confident 57.5%, known photos answered 49.9%, AUROC 0.618.

**Latency** (load + embed + search, one photo at a time, CPU): p50 40 ms, p95 51 ms.
