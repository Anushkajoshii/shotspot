# ADR-038: Everyday place names, clean titles and hand-picked covers

**Status:** accepted, 25 December 2026

A last pass over the live site, reading it as a first-time visitor would. All
550 pages answered and 88 damaged or odd image files broke nothing. These
things were wrong.

## Ask

- **"Films shot at CST station" found nothing.** A place had one name, the
  official one. `places.aliases` now holds the names Wikidata lists (CC0) plus
  a short hand-written list (`NICKNAMES` in `data_pipeline/aliases.py`), and
  `ask_search` ignores "the", "station" and "Mumbai", dashes and spaces, and
  takes the closest spelling when nothing matches (migration 0026). Every one
  of the 172 names of the places with films finds its place.
- **A place read as a title.** "Marine Drive web series" was searched as the
  title "Marine Drive". When a title finds nothing, the same words are now
  tried as a place.
- **A question of only spaces** still cost a call to the language model. It is
  refused (422), and control characters never reach the database.

## Catalogue

- **"Bala (2019 film)".** Titles found by reading articles kept Wikipedia's
  brackets, and 134 of 300 had no year. The brackets come off at load time
  (`split_title`), and the year comes from them or from the TMDB match.
  Brackets that are part of a name stay.

## Photos

- **The Gateway of India's page opened with an inscription.** The first photo
  on file was used, because Wikidata's own main photo has a licence we don't
  accept for 51 spots. `api/covers.json` names a better photo for 16 spots,
  chosen by eye from the freely licensed ones we already had. The website reads
  `photos.cover`; the API lays the same file over the bundle's catalogue, so no
  model release was needed. The search doesn't use covers.
- **ShotGuessr** used the same covers (a tree trunk was "Easy"), so it gets the
  new ones, and five more photos nobody could place are left out (ADR-029).

## Website

"1 km" instead of "1.0 km", an example place that is in Mumbai, and one clear
"Or look around Mumbai" button.

## Checked

No change to the model, index or threshold: the smoke gate is unchanged.
