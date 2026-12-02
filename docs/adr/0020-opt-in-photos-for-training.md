# ADR-020: Photos for training only with a tick, per photo

**Status:** Accepted · **Date:** 2026-12-02

## What we chose
The upload form has a box, off by default: "Help improve ShotSpot with this
photo". Only when it is ticked does the server keep a copy (`api/kept.py`):

- re-encoded from the pixels only, at most 1280 px, so no EXIF, GPS, camera
  or date survives;
- in a private Supabase Storage bucket with no public URL and no policies,
  so only the server's service key can read it;
- named by the search's random id, with nothing about the person (no IP, no
  account);
- deleted when the person presses "Delete my photo" on the result, or
  automatically after 180 days.

The person can also say where the photo really is. With the upload log's
answer and thumbs up/down, that becomes the label for the next retrain. The
box resets after every photo.

## Why
The model is weakest on exactly the photos people really send (selfies in
front of a spot, film collages, phone screenshots), and those are missing
from Wikimedia Commons. Asking for them one by one, with a clear purpose and
an easy delete, gets that data without changing the default promise of
ADR-010: without the tick, the photo is never stored.

## Trade-off
Fewer photos than keeping everything would give, and each kept photo still
needs a check by hand before training (a hint is someone's word, not proof).
