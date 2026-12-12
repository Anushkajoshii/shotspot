"""Settings read from the environment (or a local .env file)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
CACHE_DIR = DATA_DIR / "cache"


class City(BaseModel):
    """A city we collect filming locations for."""

    slug: str
    name: str
    country: str
    wikidata_qid: str
    lat: float
    lon: float
    radius_km: float
    # Landmarks need Wikipedia articles in at least this many languages.
    # Indian spots are well known but less written about, so the bar is lower.
    min_sitelinks: int = 5
    # (south, west, north, east): a spot must lie inside to belong to the city.
    bbox: tuple[float, float, float, float] | None = None
    # The city's own Wikipedia language, read for filming spots (place_films).
    wiki_lang: str | None = None


# Mumbai only (ADR-024): one city known in depth, not nine known thinly.
# Every pipeline step (Wikidata, landmarks, articles, Movie Scene Map, the
# weekly job) collects for these cities and nothing else.
CITIES: list[City] = [
    City(
        slug="mumbai",
        name="Mumbai",
        country="India",
        wikidata_qid="Q1156",
        lat=19.0760,
        lon=72.8777,
        radius_km=35,
        min_sitelinks=3,
        bbox=(18.85, 72.75, 19.35, 73.15),
        wiki_lang="mr",
    ),
]

# Wave 2 (ADR-035): built with `make city CITY=<slug>` into data/processed/<slug>/
# and judged on their own test sets. They join CITIES (and so the weekly job,
# the catalogue and the website) only once they pass their gates.
WAVE2: list[City] = [
    City(
        slug="hyderabad",
        name="Hyderabad",
        country="India",
        wikidata_qid="Q1361",
        lat=17.3850,
        lon=78.4867,
        radius_km=30,
        min_sitelinks=3,
        bbox=(17.20, 78.20, 17.65, 78.75),
        wiki_lang="te",
    ),
    City(
        slug="chennai",
        name="Chennai",
        country="India",
        wikidata_qid="Q1352",
        lat=13.0827,
        lon=80.2707,
        radius_km=30,
        min_sitelinks=3,
        bbox=(12.80, 79.95, 13.30, 80.35),
        wiki_lang="ta",
    ),
]


def city_by_slug(slug: str) -> City:
    for city in [*CITIES, *WAVE2]:
        if city.slug == slug:
            return city
    known = ", ".join(c.slug for c in [*CITIES, *WAVE2])
    raise KeyError(f"Unknown city '{slug}'. Known: {known}")


def city_dir(slug: str) -> Path:
    """Where one city's spot list, photos and labels live."""
    return PROCESSED_DIR / slug


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    shotspot_user_agent: str = "ShotSpot/0.1 (github.com/Anushkajoshii/shotspot)"
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    # TMDB "API Read Access Token" (starts with eyJ); sent as a Bearer header.
    tmdb_api_key: str = ""
    # Groq API key (starts with gsk_), for finding filming spots in articles.
    groq_api_key: str = ""
    # Mapillary client token (starts with MLY|), for street-level photos (ADR-022).
    mapillary_token: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
