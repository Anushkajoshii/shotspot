# ADR-009: The LLM is a helper, not the product

**Status:** Accepted · **Date:** 2026-11-28

## What we chose
We use Groq (free tier) for two small jobs:
1. Pulling (production, place, scene) out of news articles, as structured Pydantic output.
2. Turning a plain-English question into database filters for `/ask`.

## Rules
- Article text is untrusted data. It is quoted inside the prompt and never followed as instructions.
- Low-confidence extractions go to the review queue, not straight to the site.
- `/ask` answers only from the database. If the answer isn't there, it says "not in ShotSpot yet".
