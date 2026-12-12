# ADR-026: Only data a business may reuse

**Status:** accepted, 12 December 2026.

## Context

ShotSpot may earn money one day (build plan, "Going live and earning"). Every
photo it shows, indexes, trains or measures on must then allow commercial
reuse. A check of the data on 12 December 2026 found:

- **Photos:** all 8,863 Commons, 4,484 Mumbai Commons, 550 search (Openverse
  and Commons) and 1,196 Mapillary records carry CC0, public domain, CC BY or
  CC BY-SA. Every one of the 4,052 photos in the live bundle traces to such a
  record. No NC or ND.
- **TMDB stills:** 5,020 film backdrops were downloaded for evaluation. TMDB's
  API terms cover non-commercial use with attribution, not training or
  measuring a model on its images. Training never used them; one was a val
  query in the frozen test set v1.2 (a "film" query the release eval never
  read, as it uses photo queries only).
- **TMDB posters** on the site are allowed now (non-commercial, with the TMDB
  notice), but not once the site earns, without TMDB's commercial licence.

## Decision

- **`make licence-check`** (`data_pipeline/licence_check.py`) fails on any
  record without CC0, public domain, CC BY or CC BY-SA; on any indexed photo
  with no licence record; and on any TMDB still in the test set. Visitor
  photos pass only by their per-photo consent (ADR-020). CI runs it on the
  files in git (cover and sample photos, test set); `make promote` runs it on
  the bundle being promoted, with all local data.
- **Test set v1.3** is v1.2 without its one TMDB still. A test proves the
  release reads exactly the same queries from both, so no number changes.
- **TMDB stills are out of the code**: the downloader
  (`data_pipeline/tmdb_stills.py`) and the stills steps in the labelling,
  scene-filter and Mumbai eval code are removed. The local copies on the
  owner's computer can be deleted; that is the owner's call.
- **A switch for posters:** `NEXT_PUBLIC_TMDB_IMAGES=off` hides every TMDB
  poster (the lettered tile shows instead) and drops TMDB from the page's
  image policy. It stays on until the site earns; then either TMDB grants a
  commercial licence or it is switched off (go-live checklist).

## Consequences

- Real film frames are no longer measured at all until the private film-frame
  test set (build plan M14) exists.
- Cast lists and release dates also come from TMDB; they are facts, shown
  with TMDB's notice, and the go-live checklist covers them with the posters.
