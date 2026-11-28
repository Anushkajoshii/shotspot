# ShotSpot

**Upload a photo, reel screenshot or film frame. ShotSpot finds the exact real-world spot, and every film, series, music video and YouTube video shot there.**

> Status: early build. The live demo link, demo GIF and results table will appear here as each part lands.

---

## What it does

- **Recognise a photo.** Upload an image and get the spot on a map, the productions filmed there, or an honest "not a known spot".
- **New on ShotSpot.** A home feed of everything added in the last 14 days.
- **Explore.** Browse a city, a production ("XO Kitty") or a star's filming trail.
- **Ask in plain English.** "Which Bollywood songs were shot in Jaipur?" Answered only from the database.
- **Near Me and camera view.** Point your phone around and see what was filmed nearby.
- **Filmy Travel Wrapped.** A share card of the filming spots you've visited.

Cities covered first: **Mumbai, Jaipur and Goa**, plus **Los Angeles** and **Seoul**.

## How it works

```
photo ──► embedding model ──► FAISS top 50 ──► keypoint check ──► confident?
          (fine-tuned,          (GPS narrows      (ALIKED +          ├─ yes → spot + productions
           ONNX int8)            to 2 km first)    LightGlue)        └─ no  → "not a known spot"
```

The model is the hero. A weekly pipeline pulls new productions and places from Wikidata, TMDB and news articles, refreshes the index, and feeds the home page. Near Me, Explore and the camera view read straight from Supabase and need no model call.

The reasons behind each big choice are in [docs/adr/](docs/adr/).

## Results

_Coming in Parts 2 and 5._ The ablation table will show each step's effect, with film frames and site photos reported separately:

| Step | Recall@1 (film frames) | Recall@1 (site photos) | p95 latency |
|---|---|---|---|
| Off-the-shelf model | – | – | – |
| + fine-tuned | – | – | – |
| + film-look augmentations | – | – | – |
| + keypoint re-ranking | – | – | – |
| + int8 quantised | – | – | – |

## Run it yourself

You need a Mac or Linux machine with [uv](https://docs.astral.sh/uv/) installed.

```bash
git clone https://github.com/Anushkajoshii/shotspot.git
cd shotspot
make setup          # install Python packages and git hooks
cp .env.example .env
make test           # run the tests
make wikidata       # pull filming locations for all five cities
make commons        # download reference photos (with credits)
```

To create the database, make a free Supabase project, put its connection string in `.env` as `SUPABASE_DB_URL`, then run `make db-migrate`.

Run `make help` to see every command.

## Project layout

```
data_pipeline/   pulls data from Wikidata, Movie Scene Map, Commons, TMDB, YouTube
ml/              training, embeddings, FAISS index, re-ranking, calibration
api/             FastAPI model service (Hugging Face Space)
db/              Supabase migrations and SQL functions
evals/           test set labels and evaluation scripts
web/             React PWA
docs/adr/        architecture decision records
```

## Privacy

Uploaded photos are deleted right after the search. ShotSpot only recognises known public filming locations and never guesses where an unknown photo was taken. Star trails never show homes, hotels or recent personal travel. Details in [ADR-010](docs/adr/0010-privacy-by-default.md).

## Known limitations

- Studio sets, CGI and tight close-ups can't be matched to a real place.
- Coverage is only as good as the open data. Missing a spot? Add it on Wikidata or through the app.

## Credits and licence

Code is MIT licensed. Data keeps its own licences, listed in [DATA_CREDITS.md](DATA_CREDITS.md).
