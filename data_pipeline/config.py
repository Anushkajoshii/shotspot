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


# India first, plus Los Angeles (a well-documented filming city) for Explore.
CITIES: list[City] = [
    City(
        slug="delhi",
        name="Delhi",
        country="India",
        wikidata_qid="Q1353",
        lat=28.6139,
        lon=77.2090,
        radius_km=30,
        min_sitelinks=3,
    ),
    City(
        slug="agra",
        name="Agra",
        country="India",
        wikidata_qid="Q42941",
        lat=27.1767,
        lon=78.0081,
        radius_km=15,
        min_sitelinks=3,
    ),
    City(
        slug="hyderabad",
        name="Hyderabad",
        country="India",
        wikidata_qid="Q1361",
        lat=17.3850,
        lon=78.4867,
        radius_km=40,  # reaches Ramoji Film City
        min_sitelinks=3,
    ),
    City(
        slug="udaipur",
        name="Udaipur",
        country="India",
        wikidata_qid="Q200340",
        lat=24.5854,
        lon=73.7125,
        radius_km=20,
        min_sitelinks=3,
    ),
    City(
        slug="jodhpur",
        name="Jodhpur",
        country="India",
        wikidata_qid="Q200019",
        lat=26.2389,
        lon=73.0243,
        radius_km=20,
        min_sitelinks=3,
    ),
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
    City(
        slug="jaipur",
        name="Jaipur",
        country="India",
        wikidata_qid="Q66485",
        lat=26.9124,
        lon=75.7873,
        radius_km=25,
        min_sitelinks=3,
    ),
    City(
        slug="goa",
        name="Goa",
        country="India",
        wikidata_qid="Q1171",
        lat=15.4909,
        lon=73.8278,
        radius_km=60,
        min_sitelinks=3,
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
