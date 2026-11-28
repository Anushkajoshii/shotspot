## dinov2-small · index dinov2-small-20261128

778 places, 6165 reference photos indexed. Test: 123 site photos of held-out places (plus the same photos with a simulated film look), 201 photos of places not in the database, 0 real film frames.

| Metric | Site photos | Simulated film look | Real film frames |
|---|---|---|---|
| Recall@1 | 35.8% | 31.7% | - |
| Recall@5 | 47.2% | 45.5% | - |
| mAP@5 | 39.3% | 37.2% | - |
| Median distance error (km) | 4.9 | 11.4 | - |

**Not a known spot** (threshold 0.711, chosen on val):
abstain precision 96.4%, unknown places caught 61.7%, wrong-but-confident 75.6%, known photos answered 64.2%, AUROC 0.653.

**Latency** (load + embed + search, one photo at a time, CPU): p50 74 ms, p95 160 ms.
