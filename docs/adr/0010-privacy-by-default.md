# ADR-010: Privacy by default

**Status:** Accepted · **Date:** 2026-11-28

- Uploaded photos are deleted right after the search. They are never stored.
- The upload log keeps only the model version, the top answer, confidence, latency and the thumbs up/down. No image, no GPS.
- Photo GPS for Filmy Travel Wrapped is read in the browser and never sent.
- Phone GPS is used for the query and not stored.
- Star trails show only filming locations and public events at least 30 days old. Never homes, hotels or personal travel.
- The 30-day rule is enforced in the database (row-level security), not only in the app.
