# ADR-037: What the friends test changed in search and Ask

**Status:** accepted, 22 December 2026

A day of trying to break ShotSpot like a friend would (odd photos, odd
questions, odd links) found eleven problems. The website ones are in ADR-029
(game photos) and ADR-036 (links and missing pages). These are the rest.

## Photos

- **A blank photo was "Lodha World One, 99%".** One reference photo is a
  cut-out on a transparent background; its hidden pixels are black, so to the
  model it was a black picture, and every blank photo matched it. It is now in
  `RETIRED_PHOTO_IDS` (`ml/index.py`): skipped when searching a released
  bundle and when building the next one, so no new model release was needed.
- **One flat colour is never a place.** `is_blank` (`ml/preprocess.py`) says
  "not a known spot" when the picture's brightness hardly varies.
- **A 1 x 4000 pixel image took 609 MB.** Only the middle square of a picture
  is used, so a strip longer than 4 to 1 is cut to its middle first: 2 MB.
- **A 60 MB upload was read in full, then refused.** `api/body_limit.py`
  refuses a declared length at once and cuts the rest off at the limit.

## Ask

- **Other names.** `productions.aliases` holds the names Wikidata lists (CC0),
  in English and six Indian languages, fetched weekly
  (`data_pipeline/aliases.py`). `ask_search` ignores case, spaces, punctuation
  and the Hindi nukta, and takes the closest spelling when nothing matches.
  All 1,297 names of the 292 titles find their film.
- **Translated titles.** A title that shares no word with its English
  Wikipedia article takes the article's name. It changes two: "Sometimes
  Happiness Sometimes Sadness..." is Kabhi Khushi Kabhie Gham, and "Will You
  Marry Me?" is Mujhse Shaadi Karogi.
- **Off topic.** The language model also says whether the question is about
  filming. "Best pizza in Mumbai" gets a short note, not 20 films. It still
  writes no answers (ADR-009).
- **Wrong place.** A named title or person with nothing at the place asked
  about is searched again without the city, then the place, and the answer
  says so (`widened`).
- **Any city.** The model could only name nine cities from the first catalogue,
  so "Om Shanti Om in Chennai" lost its city and showed Mumbai with no note.
  It may now name any city; links and markup are dropped as for titles, and the
  database only compares it as a value. Bombay and the Hindi names become
  Mumbai in code.

- **Films with no spot yet.** The website only holds titles with a Mumbai spot,
  and the review tool only accepted titles on the website, so a film's first
  spot could never be approved (120 of 244 suggestions). `make review` now also
  offers titles from our Wikidata list. Approving adds the film with its
  poster, cast and names in the same transaction, so none goes live without a
  spot. A person still makes every decision.

## Checked

Smoke gate and Mumbai release evaluation: unchanged (docs/results.md).

## Not solved

- Sideways, very blurred or tiny photos mostly get "not a known spot". That is
  the safe answer; doing better is a training question.
- Ask handles about ten new questions a minute, for all visitors together:
  the free language model's limit is 8,000 tokens a minute.
- Films we have no Mumbai spot for are still missing. Finds from articles wait
  for `make review`.
