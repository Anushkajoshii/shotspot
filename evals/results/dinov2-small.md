## dinov2-small · index dinov2-small-20261128

322 places, 2556 reference photos indexed. Test: 42 site photos of held-out places (plus the same photos with a simulated film look), 84 photos of places not in the database, 0 real film frames.

| Metric | Site photos | Simulated film look | Real film frames |
|---|---|---|---|
| Recall@1 | 50.0% | 50.0% | - |
| Recall@5 | 57.1% | 57.1% | - |
| mAP@5 | 51.7% | 52.9% | - |
| Median distance error (km) | 0.1 | 0.1 | - |

**Not a known spot** (threshold 0.734, chosen on val):
abstain precision 94.0%, unknown places caught 88.1%, wrong-but-confident 42.3%, known photos answered 38.1%, AUROC 0.664.

**Latency** (load + embed + search, one photo at a time, CPU): p50 39 ms, p95 47 ms.
