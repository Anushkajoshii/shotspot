# ADR-006: Model and index ship together

**Status:** Accepted · **Date:** 2026-11-28

## What we chose
The FAISS index and the embedding model that built it share one version tag. Both are tracked with DVC and baked into the API's Docker image together. Supabase holds places, productions, people and the feed, but not the vectors.

## Why
An index built by model v3 gives nonsense answers if queried with model v4. Shipping them as one unit makes that mistake impossible. `/health` reports both versions so we can check.
