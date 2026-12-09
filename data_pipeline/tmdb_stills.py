"""Film stills of Mumbai films from TMDB: real film frames for testing and training.

ShotSpot's hardest case is a frame from a film (colour grading, letterbox,
night, actors in front). Commons has almost none. TMDB keeps "backdrops" for
most films: stills from the film itself. For every Mumbai title
(data_pipeline/mumbai_titles.py) we find the film on TMDB by its Wikidata id
and download its backdrops at 780 px wide.

Use: these stills stay on this computer, for evaluation and training only.
They are never shown on the site or put in the repository, and ShotSpot
credits TMDB as its source (DATA_CREDITS.md). Backdrops with a language
code usually carry a title or logo, so we keep only language-free ones.

Run it:  uv run python -m data_pipeline.tmdb_stills
Output:  data/raw/stills/<film qid>/<file>.jpg and data/processed/mumbai/stills.jsonl
"""

from __future__ import annotations

import argparse
import logging
from collections.abc import Iterable, Sequence

from pydantic import BaseModel

from data_pipeline.config import PROCESSED_DIR, RAW_DIR, ROOT, get_settings
from data_pipeline.http import PoliteClient
from data_pipeline.io import read_jsonl, write_jsonl

log = logging.getLogger(__name__)

API = "https://api.themoviedb.org/3"
IMAGES = "https://image.tmdb.org/t/p/w780"
TITLES = PROCESSED_DIR / "mumbai" / "titles.jsonl"
OUT = PROCESSED_DIR / "mumbai" / "stills.jsonl"
STILLS_DIR = RAW_DIR / "stills"
MAX_PER_FILM = 30


class Still(BaseModel):
    still_id: str  # TMDB file name without extension
    production_qid: str
    title: str
    tmdb_id: int
    path: str  # relative to the repository root
    width: int
    height: int
    source_url: str


def pick_backdrops(images: dict, limit: int = MAX_PER_FILM) -> list[dict]:
    """Language-free backdrops (no title text or logo), best-voted first."""
    clean = [b for b in images.get("backdrops", []) if not b.get("iso_639_1")]
    clean.sort(key=lambda b: (-(b.get("vote_count") or 0), b.get("file_path", "")))
    return clean[:limit]


def stills_for(client: PoliteClient, qid: str, title: str, download: bool = True) -> list[Still]:
    found = client.get_json(f"{API}/find/{qid}", {"external_source": "wikidata_id"})
    movies = found.get("movie_results") or []
    if not movies:
        return []
    tmdb_id = int(movies[0]["id"])
    out = []
    for b in pick_backdrops(client.get_json(f"{API}/movie/{tmdb_id}/images")):
        name = b["file_path"].lstrip("/")
        dest = STILLS_DIR / qid / name
        if download and not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            client.download(IMAGES + "/" + name, dest)
        out.append(
            Still(
                still_id=name.rsplit(".", 1)[0],
                production_qid=qid,
                title=title,
                tmdb_id=tmdb_id,
                path=str(dest.relative_to(ROOT)),
                width=int(b.get("width") or 0),
                height=int(b.get("height") or 0),
                source_url=f"https://www.themoviedb.org/movie/{tmdb_id}/images/backdrops",
            )
        )
    return out


def run(titles: Iterable[dict], download: bool = True) -> int:
    token = get_settings().tmdb_api_key
    if not token:
        raise SystemExit("Set TMDB_API_KEY in .env (the read access token).")
    stills: list[Still] = []
    with PoliteClient(
        min_interval_s=0.05,
        headers={"Authorization": f"Bearer {token}"},
        auth_host="api.themoviedb.org",
    ) as client:
        for i, t in enumerate(titles, 1):
            try:
                stills += stills_for(client, t["wikidata_qid"], t["title"], download)
            except Exception as e:  # one bad film shouldn't stop the run
                log.warning("Skipped %s: %s", t["title"], type(e).__name__)
            if i % 100 == 0:
                log.info("%d films, %d stills so far", i, len(stills))
    return write_jsonl(OUT, stills)


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--no-download", action="store_true")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    n = run(read_jsonl(TITLES), download=not args.no_download)
    print(f"Wrote {n} stills to {OUT}")


if __name__ == "__main__":
    main()
