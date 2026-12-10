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
    ),
]


def city_by_slug(slug: str) -> City:
    for city in CITIES:
        if city.slug == slug:
            return city
    raise KeyError(f"Unknown city '{slug}'. Known: {', '.join(c.slug for c in CITIES)}")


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
