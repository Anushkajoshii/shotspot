## dinov2-small-ft-ms · index dinov2-small-ft-ms-20261128

778 places, 6165 reference photos indexed. Test: 123 site photos of held-out places (plus the same photos with a simulated film look), 201 photos of places not in the database, 0 real film frames.

| Metric | Site photos | Simulated film look | Real film frames |
|---|---|---|---|
| Recall@1 | 35.8% | 35.0% | - |
| Recall@5 | 47.2% | 50.4% | - |
| mAP@5 | 39.9% | 40.6% | - |
| Median distance error (km) | 4.1 | 7.3 | - |

**Not a known spot** (threshold 0.673, chosen on val):
abstain precision 99.4%, unknown places caught 59.7%, wrong-but-confident 72.8%, known photos answered 62.6%, AUROC 0.628.

**Latency** (load + embed + search, one photo at a time, CPU): p50 24 ms, p95 37 ms.
