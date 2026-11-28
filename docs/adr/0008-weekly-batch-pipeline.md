# ADR-008: A weekly batch pipeline, not real time

**Status:** Accepted · **Date:** 2026-11-28

## What we chose
A GitHub Actions cron job runs once a week: it pulls new productions and places, extracts new spots, refreshes the index and updates the "New on ShotSpot" feed.

Every record gets `added_at`, `source`, `confidence` and `precision` (city, area or exact spot). `added_at` drives the home feed. `precision` decides whether a place appears in the camera view (only exact spots do).

## Why
New releases arrive weekly at most. A weekly batch is simple, free and easy to re-run if something breaks.
