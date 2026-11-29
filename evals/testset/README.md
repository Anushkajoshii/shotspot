# Test set

`labels.csv` lists every test image and the right answer. **Only the labels live in git.** The images stay on your machine (or in DVC), never in the repo.

| Column | Meaning |
|---|---|
| `image_id` | `commons:<id>` for Commons photos, anything unique for your own frames |
| `place_key` | The right place's Wikidata ID (for example `Q864862`). Empty for unknown places |
| `kind` | `site` (Commons photo), `film` (a frame you captured) or `unknown` (a place not in the database) |
| `file` | Where the image is. Commons photos point at `data/raw/photos/`, film frames at `evals/testset/images/` |

## Test set v2 (632 images)
Made automatically by `make eval`, from places held out of training:
- up to 4 Commons photos per test place, never more than half its photos (`site`): 431 photos of 125 places;
- the photos of the test half of the "unknown" places (`unknown`): 201 photos.

v1 used one photo per place (326 images). More photos per place makes the numbers steadier: the confidence intervals in the report are about half as wide.

## Simulated film look
`make eval` also tests the same site photos with a fixed film treatment (see `evals/film_look.py`). That column is a stand-in until there are enough real frames.

## Adding film frames
1. Pause the film, song or video at a scene shot at a place in ShotSpot, and take a screenshot.
2. Save it as `evals/testset/images/<something>.jpg`. Git ignores this folder.
3. Add a row: `my-frame-001,Q864862,film,images/my-frame-001.jpg`
4. Run `make eval`. Film frames get their own column in the results.

Film frames are used **only to measure the model**. They are never used for training, never committed and never shown in the app (ADR-011).
