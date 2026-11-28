# ADR-007: ONNX int8 on a free CPU

**Status:** Accepted · **Date:** 2026-11-28

## What we chose
Export the embedding model to ONNX, quantise it to int8 and serve it with ONNX Runtime on a CPU-only server (Google Cloud Run, see ADR-015).

## Why
Free hosting has no GPU. Int8 usually makes the model several times faster and smaller, for a small accuracy cost. We record both the speed-up and the accuracy cost in the ablation table, so the trade-off is visible.

## Update (Part 3)
The API already runs the model through ONNX Runtime (fp32), with our own Pillow/NumPy preprocessing that matches the original to 99.9999% cosine similarity. The image needs no PyTorch: about 490 MB instead of about 2 GB. On 2 CPUs, p50 is 218 ms. int8 quantisation follows in Part 5, with its accuracy cost measured.
