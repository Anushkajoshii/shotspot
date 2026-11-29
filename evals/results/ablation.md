# Ablation

Held-out test set: 123 site photos of places the model never trained on. "Film look" is the same photos with a fixed simulated film treatment.

| Step | Recall@1 · site | Recall@5 · site | Recall@1 · film look | Recall@5 · film look | Abstain precision |
|---|---|---|---|---|---|
| Off-the-shelf DINOv2-small | 35.8% | 47.2% | 31.7% | 45.5% | 96.4% |
| + fine-tuned (Multi-Similarity) | 35.8% | 47.2% | 35.0% | 50.4% | 99.4% |
| + film-look augmentations | 39.0% | 49.6% | 39.0% | 50.4% | 96.4% |
| + keypoint re-ranking | coming | | | | |
| + int8 quantised | coming | | | | |
