# ADR-032: Filming spots from Hindi, Marathi and Gujarati Wikipedia

**Status:** accepted, 12 December 2026.

## Context

Mumbai's films are mostly Hindi and Marathi, and many spot articles in those
languages name films shot there that the English article doesn't. Build plan
M17: Hindi, Marathi and Gujarati extraction, cross-script name matching, and
a claim verifier with a review queue.

## Decision

- `data_pipeline/place_films.py --lang hi|mr|gu` reads each Mumbai spot's
  article in that language, found through Wikidata's sitelinks. Sentences end
  at the danda (।) or a full stop. A sentence counts when it has one of the
  language's filming words (Hindi फ़िल्माया, शूटिंग, चित्रित; Marathi
  चित्रीकरण; Gujarati ફિલ્માંકન, શૂટિંગ…) and none of its "not here" words
  (gunfire, refused permission, a replica set).
- **Cross-script matching through Wikidata.** Titles there are rarely in
  italics, so any article link in such a sentence is a candidate. A
  candidate counts only if its Wikidata item is a film or series. "दीवार
  (1975 फ़िल्म)" and "Deewaar" are then the same item, with no
  transliteration guesswork.
- **The claim verifier, and review.** Every find has a known spot, a filming
  word, a film-or-series item and a quoted source sentence. English finds go
  live (ADR-009). These three languages' finds are saved as `pending_review`
  with confidence 0.7, because the keyword lists haven't been checked by
  native speakers yet. They reach the site only through `make review`.
- Output in `data/processed/place_films_<lang>/`. The loader and the bundle
  read those folders; the bundle shows only live links.

## Consequences

- The weekly job reads 100 spot articles per language each run (step
  `place_films_langs`), so its finds reach the review queue without this
  computer. A first local run found 19 links in Hindi (10 new, all at
  Dharavi), 4 in Marathi (all new, Madh Island) and none in Gujarati.

- Once a native speaker has checked a language's words and a sample of its
  finds, that language can be switched to live, as English is.
- The plan's target of 150+ spots and 300+ Hindi/Marathi films linked needs
  more than spot articles. Film articles in these languages (`extract.py` per
  language) are the next source.
