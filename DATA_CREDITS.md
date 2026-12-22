# Data credits

ShotSpot's code is © Anushka Joshi under the MIT licence (see LICENSE). The data it uses keeps its own licence. Here is where everything comes from.

| Source | What we use | Licence | How we credit it |
|---|---|---|---|
| [Wikidata](https://www.wikidata.org) | Filming locations (P915), coordinates (P625), cast (P161), singers (P175), directors (P57), other names of titles (labels and aliases) | CC0 | Link to the Wikidata item on every record |
| [Wikipedia](https://www.wikipedia.org) in English, Hindi, Marathi, Gujarati, Telugu and Tamil | Filming spots read from place and film articles; at most one sentence quoted as a scene note. Finds in Indian languages wait for review (ADR-032, ADR-035) | CC BY-SA 4.0 | Link to the article on every record (`source_url`) |
| [Movie Scene Map](https://moviescenemap.com) | Extra filming locations | CC0 | Listed here; `source = moviescenemap` on each record |
| [Wikimedia Commons](https://commons.wikimedia.org) | Reference photos of places | Per photo: CC0, public domain, CC BY or CC BY-SA only | Author and licence shown next to every photo |
| [Google Landmarks Dataset v2](https://github.com/cvdfoundation/google-landmark) (Weyand et al., CVPR 2020) | Extra training photos: the "clean" images of 19 of the 500 training archives, shrunk to 512 px, landmarks that are our places left out | Labels CC BY 4.0 (Google); images CC BY or freer, never ND | Training only, never shown in the app; each image's author and licence are kept with it (`data/raw/gldv2/attribution.csv`) |
| [TMDB](https://www.themoviedb.org) | Posters, cast, release dates. No TMDB images are used to train or measure the model (ADR-026) | TMDB API terms: non-commercial with this notice; posters switch off (`NEXT_PUBLIC_TMDB_IMAGES=off`) before the site earns, unless TMDB grants a commercial licence | "This product uses the TMDB API but is not endorsed or certified by TMDB." |
| [YouTube](https://www.youtube.com) | Official clips | YouTube API terms | Played only through the official embed; nothing downloaded |
| [Mapillary](https://www.mapillary.com) | Street-level imagery in Explore; street photos of Mumbai, Hyderabad and Chennai spots for training and evaluation | CC BY-SA | Shown with Mapillary attribution |
| [Openverse](https://openverse.org) (Flickr and other CC sources), and Commons files taken within 150 m of a spot | Extra reference photos for thin spots in Mumbai, Hyderabad and Chennai, kept only when keypoints confirm the spot (`data_pipeline/mumbai_search.py`) | CC0, public domain, CC BY, CC BY-SA only (no NC, no ND) | Photographer, licence and source page stored per photo in `search.jsonl` |
| [OpenStreetMap](https://www.openstreetmap.org) | Map tiles and geocoding (Nominatim) | ODbL | "© OpenStreetMap contributors" on the map |

## How it's enforced

`make licence-check` fails on any photo or record without CC0, public domain, CC BY or CC BY-SA, on any photo in a bundle's index without a licence record, and on any TMDB still in the test set. CI runs it on every pull request and `make promote` on every release (ADR-026).

## What we never use

- Film stills or frames downloaded from streaming sites or YouTube.
- Commons photos with NonCommercial (NC) or NoDerivatives (ND) licences.
- TMDB images (stills or posters) for training or measuring the model.

The film frames in our private test set are used only to measure the model. They are not in this repo and are never shown in the app.
