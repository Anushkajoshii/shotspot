# ADR-013: Landmarks before filming links

**Status:** Accepted · **Date:** 2026-11-28

## The problem
Wikidata records very few filming locations in India. For Mumbai, Jaipur and Goa together it lists only about 4 exact spots, against 184 in Los Angeles. An India-first product can't launch on 4 spots, and a test set built on them would mean nothing.

## What we chose
We also collect **notable public landmarks** in each city (forts, palaces, beaches, temples, stations, markets, gates) from Wikidata, and make them recognisable spots even before any film is linked to them.

- "Notable" means Wikipedia articles in at least 5 languages, plus a Commons photo category.
- Only public place types are allowed. There are no homes, hotels or offices, and a test checks this (ADR-004).
- Each record keeps its source (`wikidata-landmark`), so we always know which places have a confirmed filming link.

Productions are linked to these spots later, from Movie Scene Map, news articles (Part 6) and user submissions. Until then, the spot page says "No productions linked yet. Know one? Add it."

## Why
Films and songs are shot at the same famous places again and again, so these landmarks are exactly what users will upload. Recognising the place is the hard part (the model). Linking productions is a data problem that the weekly pipeline and the community solve over time.

## What it costs us
Some spots will show no productions at first. We report how many places have a confirmed filming link, per city, so this gap stays visible.
