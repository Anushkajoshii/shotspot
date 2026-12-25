# ADR-029: ShotGuessr, a daily game played in the browser

**Status:** accepted, 12 December 2026. The daily rounds ended on 26 December 2026
([ADR-039](0039-full-screen-map-and-replayable-game.md)); the photo rounds are still used.

## Context

Build plan M19: a daily reason to come back. Five Mumbai spot photos a day,
guess each on the map, score by distance, share the result.

## Decision

- **Rounds.** `data_pipeline/guessr_rounds.py` takes every catalogue spot with
  a credited, freely licensed Commons photo (the licence rule: no NC, no ND)
  and writes `web/src/lib/guessr.json`: 231 rounds today. The photo is shown
  with its author and licence; the link to its Commons page appears after the
  guess, because the file name gives the answer away.
- **Difficulty.** From the model's own error analysis: 9 of 10 of its wrong
  answers name a spot within 1 km, so lookalike neighbours add difficulty (up
  to 2 points), and fame (Wikipedia language editions) counts most, because
  a person guessing on a map knows famous places. Each day runs easiest first.
- **The same game for everyone.** The day follows India's date. Days walk
  through one fixed shuffle of all spots, five at a time, so no spot repeats
  for about 27 days (137 spots since 22 December, below); each pass gets a new shuffle.
- **Score.** 1,000 points within 50 m, halving about every 1.4 km. The share
  text has the game number, total and one coloured square per round, and no
  spot names.
- **Nothing leaves the phone.** Today's progress is kept in localStorage. No
  account, no request per guess.

- **No photo that names the place** (22 December). A test by hand found that
  many photos show the answer: station boards, shop signs, captions. All 231
  were looked at, and the ones that name the place or show no place (a
  portrait, a map) are listed with the reason in
  `data_pipeline/guessr_skip.json`. 137 rounds are left. A photo is listed,
  not a spot, so a spot returns when its catalogue photo changes. New photos
  need the same look before `guessr_rounds` is run.

## Not yet, and why

Anonymous aggregates (how far people were off per spot) and wrong-guess pairs
as hard-negative candidates both need the browser to write to the database.
That waits for bot protection at go-live (Turnstile, ADR-025), so a script
can't fill the table with junk.

## Consequences

- A new catalogue photo becomes a round when `guessr_rounds` is run again;
  the order of later days changes then, so run it between passes, not mid-pass.
