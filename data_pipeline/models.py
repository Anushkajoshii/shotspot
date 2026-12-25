"""The records the pipeline produces. They mirror the Supabase tables."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Precision = Literal["city", "area", "spot"]
ProductionType = Literal["film", "series", "music_video", "youtube"]


class Place(BaseModel):
    name: str
    wikidata_qid: str | None = None
    city: str
    country: str
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    precision: Precision = "spot"
    commons_category: str | None = None
    image: str | None = None  # Commons file name of the main photo (P18)
    popularity: int = 0
    aliases: list[str] | None = None  # other names (data_pipeline/aliases.py); None: not asked
    source: str
    source_url: str | None = None

    @property
    def key(self) -> str:
        return self.wikidata_qid or f"{self.name.lower()}@{self.lat:.4f},{self.lon:.4f}"


class Production(BaseModel):
    title: str
    type: ProductionType
    year: int | None = None
    wikidata_qid: str | None = None
    tmdb_id: int | None = None
    imdb_id: str | None = None
    poster_url: str | None = None
    youtube_id: str | None = None  # official trailer, played through YouTube's embed
    aliases: list[str] | None = None  # other names (data_pipeline/aliases.py); None: not asked
    source: str
    source_url: str | None = None


class Person(BaseModel):
    name: str
    wikidata_qid: str | None = None
    tmdb_id: int | None = None
    source: str


class Shot(BaseModel):
    """One production filmed at one place."""

    production_qid: str
    place_key: str
    scene_note: str | None = None
    confidence: float = Field(default=1.0, ge=0, le=1)
    # Spots from articles wait for review unless they are certain (ADR-009).
    status: Literal["live", "pending_review"] = "live"
    source: str
    source_url: str | None = None


class Credit(BaseModel):
    production_qid: str
    person_qid: str
    role: Literal["actor", "singer", "director"] = "actor"


class Photo(BaseModel):
    place_key: str
    url: str
    file_name: str
    author: str
    licence: str
    licence_url: str | None = None
    commons_id: int
    width: int | None = None
    height: int | None = None
    local_path: str | None = None


class TmdbMatch(BaseModel):
    """One of our productions found on TMDB."""

    production_qid: str
    tmdb_id: int
    poster_url: str | None = None
    youtube_id: str | None = None
    year: int | None = None


class TmdbPerson(BaseModel):
    tmdb_id: int
    name: str


class TmdbCredit(BaseModel):
    """A TMDB person credited on a production, which is keyed by its TMDB id."""

    production_type: Literal["film", "series"]
    production_tmdb_id: int
    person_tmdb_id: int
    role: Literal["actor", "director"]
