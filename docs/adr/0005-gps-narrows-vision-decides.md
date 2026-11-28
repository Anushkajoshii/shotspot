# ADR-005: GPS narrows, vision decides

**Status:** Accepted · **Date:** 2026-11-28

## What we chose
When a photo (EXIF) or the phone gives a location, we first shrink the candidates to places within about 2 km, using a PostGIS radius search. Then the model picks among them.

## Why
Faster and more accurate, because the model chooses between 20 places instead of 20,000. The Near Me and camera features use only GPS and need no model call at all.

## What it costs us
Wrong GPS (old EXIF, indoor phone fix) can hide the right answer. If nothing nearby matches well, we fall back to a full search.
