# ADR-028: Fill thin spots: photos found by location, and a public work list

**Status:** accepted, 12 December 2026.

## Context

Accuracy follows coverage (ADR-022): a spot with 10 or more photos in the
index is named right first time 85-92% of the time, and one with under 5 only
about a third of the time. On 12 December, 130 of Mumbai's 238 spots had fewer
than 10 photos and 7 had none. Commons categories were already used in full,
and text search finds only files whose names mention the spot.

## Decision

1. **Find photos by where they were taken.** For thin spots,
   `data_pipeline/mumbai_search.py` also asks Commons for files whose camera
   stood within 150 m of the spot (`commons-geo`), whatever category they're in.
   Like every search hit, a file found this way is only a candidate: it joins a
   spot once keypoints match it to that spot's own category photos by another
   photographer (`evals/mumbai_labels.py verify-search`). 150 m of a station
   also holds the street outside it; the keypoint check is what tells them
   apart. Same licence rule as before (no NC, no ND), same credits.
2. **Earlier finds stay.** The search used to rewrite its list from scratch;
   it now keeps earlier rows, so a photo a released bundle uses never loses its
   licence record because a search stopped returning it.
3. **Show the gaps.** `/work` ("Complete the map", first called "Help wanted", migration 0023 `work_list`) lists
   spots with fewer than 10 photos, fewest first, and titles linked to Mumbai
   but to no spot in it. A thin spot's page asks for a photo. Both point to the
   existing ways to help: tick "Help improve ShotSpot" on a search (ADR-021),
   or add a spot with a source. Only public catalogue facts; nothing about
   visitors.

## Consequences

- Each refresh needs a release: verify the new candidates, rebuild the index,
  run the release eval and promote only if no gate fails (ADR-027).
- The work list shrinks as the index grows: `make coverage` updates the photo
  counts it reads.

## Measured, 12 December 2026

The first full run of the location search found 889 candidates for 157 thin
spots (339 of them new, by location). The scene filter dropped 240 that don't
show a place; 649 were keypoint-checked against each spot's own Commons
category photos. Only **30 pass the 50-inlier gate (14 spots)**, and only
**5 of those are new** to the index.

| Inliers | Checks |
|---|---|
| 0 (no partner photo to check against) | 57 |
| 1–19 | 452 |
| 20–34 | 98 |
| 35–49 | 12 |
| 50 and more | 30 |

A photo taken within 150 m of a spot usually shows its surroundings, not the
spot, so the gate is right to refuse it, and isn't lowered. Five photos aren't
worth a release, so none was made. Photos from visitors ("Help improve
ShotSpot", ADR-021) and people answering the `/work` list are the better
source for thin spots.
