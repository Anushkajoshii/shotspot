# ADR-019: The weekly job refreshes data, not the model's index

**Status:** Accepted · **Date:** 2026-12-01

## What we chose
The weekly job updates everything that is plain data: titles, spots, cast,
posters and the "New on ShotSpot" feed. It does **not** rebuild the search
index. It counts the places the live index doesn't know yet and keeps one
GitHub issue up to date with that number.

## Why
The index is built by the model from reference photos, and the two ship
together (ADR-006). Every model release passes the full evaluation and the
smoke gate before it can go live (ADR-014). An unattended job that rebuilt
and deployed the index would skip those gates, and would also need write
access to the bundles bucket and the deploy identity, which is more power
than a data job should have.

## Trade-off
A new place shows up on Explore, trails and the feed the same week, but the
photo search learns it only at the next model release. The issue makes that
gap visible.
