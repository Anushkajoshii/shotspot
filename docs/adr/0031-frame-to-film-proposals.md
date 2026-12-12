# ADR-031: Frame-to-film links are proposals until a person checks them

**Status:** accepted, 12 December 2026.

## Context

The biggest gap in ShotSpot's data is which film was shot at which spot: only
a few dozen Mumbai spots list a film, and open data mostly says "shot in
Mumbai". Visitors already search film screenshots, and the model names the
spot. What it can't know is the film. The visitor usually does.

Build plan M21: store only embeddings of visitors' screenshots, send link
proposals to the review queue, and let none go live without review.

## Decision

- After a confident answer, the result asks "From a film or series? Which
  one?" (`FrameFilmNote`). `POST /frame-film` takes the search's random id and
  the title.
- The API keeps each answered search's embedding, spot, confidence and model
  version **in memory for 15 minutes** (`RecentAnswers`), and nowhere else. A
  title sent in that time becomes one row in `frame_links` (migration 0024):
  those facts plus the visitor's words. Never the image, never an IP address.
  Without a confident answer there's nothing to propose.
- Protections as for suggestions: plain-text title, a hidden field for bots,
  3 every 10 minutes per visitor, 300 a day in all, one proposal per search,
  and always the same 204 reply.
- `frame_links` is server-only (row-level security on, no policies, no grants
  to the website's roles). Every row starts `pending`.
- `make review` lists proposals with the model's confidence. Accepting one
  means picking the real title. That creates a live shot with source
  `frame-match` at the spot the model named. Rejecting deletes the
  embedding. The database refuses an "accepted" row without its title and shot.

## Consequences

- Accepted proposals keep their embedding: once several visitors' frames of
  one film agree on a spot, they can be ranked as stronger evidence, and they
  are the real film frames M14's evaluation wants (with consent, as features
  only).
- The privacy page says what is kept and for how long.
- A title the catalogue doesn't have yet can't be accepted; the reviewer adds
  the title first (the weekly load, or by hand).
