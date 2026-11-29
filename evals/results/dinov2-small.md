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

**Not a known spot** (threshold 0.634, chosen on val):
abstain precision 93.4%, unknown places caught 42.8%, wrong-but-confident 71.3%, known photos answered 74.2%, AUROC 0.626.

**Latency** (load + embed + search, one photo at a time, CPU): p50 39 ms, p95 57 ms.
