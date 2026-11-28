# ADR-007: ONNX int8 on a free CPU

**Status:** Accepted · **Date:** 2026-11-28

## What we chose
Export the embedding model to ONNX, quantise it to int8 and serve it with ONNX Runtime on a free Hugging Face Space (CPU only).

## Why
Free hosting has no GPU. Int8 usually makes the model several times faster and smaller, for a small accuracy cost. We record both the speed-up and the accuracy cost in the ablation table, so the trade-off is visible.
