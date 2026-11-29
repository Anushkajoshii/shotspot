## dinov2-small-ft-film-rerank · index dinov2-small-ft-film + keypoint re-ranking

None places, None reference photos indexed. Test: 431 site photos of held-out places (plus the same photos with a simulated film look), 201 photos of places not in the database, 0 real film frames.

| Metric | Site photos | Simulated film look | Real film frames |
|---|---|---|---|
| Recall@1 | 36.4% (32 to 41) | 30.4% (26 to 35) | - |
| Recall@5 | 49.9% (45 to 55) | 44.5% (40 to 49) | - |
| mAP@5 | 41.3% | 35.0% | - |
| Median distance error (km) | 4.4 | 9.8 | - |

Brackets: 95% confidence interval (bootstrap over test photos).

| City | Test photos | Recall@1 · site |
|---|---|---|
| Goa | 10 | 10.0% |
| Jaipur | 12 | 91.7% |
| Los Angeles | 143 | 36.4% |
| Mumbai | 63 | 54.0% |
| Seoul | 203 | 29.1% |

**Not a known spot** (threshold 0.730, chosen on val):
abstain precision 92.8%, unknown places caught 58.7%, wrong-but-confident 61.4%, known photos answered 63.1%, AUROC 0.637.
