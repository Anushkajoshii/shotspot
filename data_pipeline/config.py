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


# India first, plus Los Angeles and Seoul for Explore.
CITIES: list[City] = [
    City(
        slug="mumbai",
        name="Mumbai",
        country="India",
        wikidata_qid="Q1156",
        lat=19.0760,
        lon=72.8777,
        radius_km=35,
    ),
    City(
        slug="jaipur",
        name="Jaipur",
        country="India",
        wikidata_qid="Q66485",
        lat=26.9124,
        lon=75.7873,
        radius_km=25,
    ),
    City(
        slug="goa",
        name="Goa",
        country="India",
        wikidata_qid="Q1171",
        lat=15.4909,
        lon=73.8278,
        radius_km=60,
    ),
    City(
        slug="los-angeles",
        name="Los Angeles",
        country="United States",
        wikidata_qid="Q65",
        lat=34.0522,
        lon=-118.2437,
        radius_km=50,
    ),
    City(
        slug="seoul",
        name="Seoul",
        country="South Korea",
        wikidata_qid="Q8684",
        lat=37.5665,
        lon=126.9780,
        radius_km=30,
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


@lru_cache
def get_settings() -> Settings:
    return Settings()
