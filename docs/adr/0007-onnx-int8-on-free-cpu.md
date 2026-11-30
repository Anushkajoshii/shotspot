# ADR-007: ONNX int8 on a free CPU

**Status:** Accepted · **Date:** 2026-11-28

## What we chose
Export the embedding model to ONNX, quantise it to int8 and serve it with ONNX Runtime on a CPU-only server (Google Cloud Run, see ADR-015).

## Why
Free hosting has no GPU. Int8 usually makes the model several times faster and smaller, for a small accuracy cost. We record both the speed-up and the accuracy cost in the ablation table, so the trade-off is visible.

## Update (Part 3)
The API already runs the model through ONNX Runtime (fp32), with our own Pillow/NumPy preprocessing that matches the original to 99.9999% cosine similarity. The image needs no PyTorch: about 490 MB instead of about 2 GB. On 2 CPUs, p50 is 218 ms. int8 quantisation follows in Part 5, with its accuracy cost measured.

## Result (milestone 19)
Dynamic int8 quantization (per-channel weights for the matrix multiplications, made by `ml/quantize.py`), measured on test set v2 and in the production image limited to 2 CPUs:

| | fp32 | int8 |
|---|---|---|
| Model file | 88 MB | 25 MB |
| Time per photo (p50 / p95) | 81 / 88 ms | 45 / 49 ms |
| Memory in use | 327 MB | 159 MB |
| Recall@1 · site | 35.5% | 34.1% |
| Recall@5 · site | 49.9% | 49.2% |
| Right answers at the 80% promise | 80.2% | 78.1% |
| Calibration error | 0.046 | 0.025 |

## Decision
**fp32 stays in production for now.** Both are fast (a request is about 0.3 s round trip, mostly network), and int8 consistently costs about one point of accuracy, slipping just below the 80% promise. The int8 bundle (`dinov2-small-ft-film-int8-20261130-cal-all`) is built, checked through the API and uploaded. Switching is a one-line change to `api/BUNDLE_VERSION`.

**Switch to int8 when** traffic makes compute or memory matter: it halves memory and saves about 45% of CPU time per photo, which keeps Cloud Run inside the free tier for longer.
