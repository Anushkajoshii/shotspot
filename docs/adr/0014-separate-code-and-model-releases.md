# ADR-014: Code and model released on purpose, both recorded in git

**Status:** Accepted · **Date:** 2026-11-29 (revised for Cloud Run, see ADR-015)

## The problem
The model bundle (about 100 MB: model, index and place catalog) is built from data in DVC, not git. It shouldn't change because a docs typo was fixed, and a new model needs a human look at its numbers before going live.

## What we chose
- Bundles live in a **private Cloud Storage bucket**, one folder per version.
- The one-line file **`api/BUNDLE_VERSION`** names the bundle that should be live.
- **Every merge to `main`** builds one image containing the current code plus that bundle, deploys it to Cloud Run, and checks that `/health` reports the expected model version.
- **Releasing a model** means:
  1. `make bundle`
  2. `make upload-bundle`
  3. a PR that changes `api/BUNDLE_VERSION`, reviewed like any other change.
- The bundle carries checksums. The API refuses to start if any file is missing or damaged, and the deploy refuses a bundle whose version doesn't match.
- CI builds the real image with a tiny stand-in bundle and calls its endpoints on every PR.

## Why
Which code and which model were live at any moment is always in git history, and rolling back is a revert. Models still need a deliberate step, but releasing one is an ordinary reviewed PR.

## What it costs us
Bundles must be uploaded before the PR that names them. The deploy fails clearly if one is missing.

## Update (milestone 20)
Releasing a model now goes through gates: `make promote` checks the full test-set results against the current production model and runs the smoke eval before registering the bundle in the MLflow registry (`production` alias) and setting `api/BUNDLE_VERSION`. Every PR also runs the smoke eval in CI, so a worse model, or code that breaks recognition, can't be merged.
