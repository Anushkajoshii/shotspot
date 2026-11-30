# The review queue

Nothing a visitor suggests, and nothing uncertain from an article, is shown
on ShotSpot until a person approves it. Run on your computer:

```bash
make review
```

It shows each waiting item with the closest titles and places it could find:

```
[submission 12] Dil Chahta Hai @ Chapora Fort, Goa
   from: visitor, 2026-12-01
   link: https://example.org/story
   title 1: Dil Chahta Hai (2001, film) #431
   place 1: Chapora Fort, Goa #88
   accept as 'TITLE PLACE' numbers (e.g. 1 2), 'TITLE new LAT LON' for a new place,
   [r]eject, [s]kip, [q]uit? 1 1
   live.
```

- **Accept** with the numbers of the right title and place; the spot is live
  at once (source `community`, with the visitor's link as its source).
- **A place we don't have yet:** `1 new 34.1100 -118.2050` creates it at those
  coordinates (find them on OpenStreetMap or Google Maps) and accepts.
- **Reject** with `r` and an optional note. **Skip** with `s`.
- Article spots below 80% confidence show as `[shot …]`: `a` approves, `r` rejects.

Every decision is saved at once with its time and note; nothing is deleted.
`make review ARGS=list` only lists what's waiting.

## What's in the queue

| From | How it gets there |
|---|---|
| Visitors | The **Add a spot** page (`POST /submit`), with spam limits |
| Articles | Filming spots found in Wikipedia articles (`make extract`) that name a place ShotSpot doesn't know yet; queued once by `make db-load` / the weekly run |
| Articles, uncertain | Spots matched to a known place with less than 80% confidence (`status = 'pending_review'`) |

## Safety

The tool connects with your admin database address (`SUPABASE_DB_URL`), so
only you can run it. Text from visitors is shown with control and
text-direction characters removed, so a suggestion can't hide or fake
anything in your terminal.
