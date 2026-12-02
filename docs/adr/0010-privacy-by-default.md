# ADR-010: Privacy by default

**Status:** Accepted · **Date:** 2026-11-28

- Uploaded photos are deleted right after the search. They are never stored, unless the person ticks "Help improve ShotSpot" for that photo (ADR-020).
- The upload log keeps only the model version, the top answer, confidence, latency and the thumbs up/down (plus, for a photo given to us, that it was kept and where the person says it is). No GPS, no IP.
- A photo's own GPS ("Use the photo's location") is read in the browser and never sent; only the search uses it.
- Phone GPS is used for the query and not stored.
- Star trails show only filming locations and public events at least 30 days old. Never homes, hotels or personal travel.
- The 30-day rule is enforced in the database (row-level security), not only in the app.
