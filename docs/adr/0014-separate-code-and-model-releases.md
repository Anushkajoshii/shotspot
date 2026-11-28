# ADR-014: Separate code and model releases

**Status:** Accepted · **Date:** 2026-11-29

## The problem
The model bundle (about 100 MB: model, index and place catalog) is built from data that lives in DVC, not git. CI can't rebuild it on every merge, and it shouldn't change just because a docs typo was fixed.

## What we chose
- **Code** deploys automatically to the Hugging Face Space after CI passes on `main`.
- **Models** are released by hand with `make release-model`, after the evaluation is checked.
- The bundle carries its own version and checksums. The API refuses to start if any file is missing or damaged, and `/health` shows which model is live.
- CI builds the real Docker image with a tiny stand-in bundle and calls the real endpoints, so a broken image never ships.

## Why
Models need a human look at the numbers before going live. Code needs fast, boring, automatic deploys. Keeping them apart gives both.

## What it costs us
Two release steps instead of one. Part 5 adds an evaluation gate in CI, so a model with worse Recall@5 can't be released.
