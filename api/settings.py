"""API settings from environment variables (Space variables and secrets in prod)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    bundle_dir: Path = Field(default=ROOT / "bundle", alias="SHOTSPOT_BUNDLE_DIR")
    # Web origins allowed to call the API from a browser (comma separated).
    allowed_origins: str = Field(
        default="http://localhost:3000,http://localhost:5173", alias="SHOTSPOT_ALLOWED_ORIGINS"
    )
    # Optional pattern for preview websites (each Vercel preview has its own
    # address). Must be anchored and include your own team slug, e.g.
    # ^https://shotspot-[a-z0-9-]+-yourteam\.vercel\.app$ , so only YOUR
    # previews match, never someone else's .vercel.app site. Empty = off.
    allowed_origin_regex: str = Field(default="", alias="SHOTSPOT_ALLOWED_ORIGIN_REGEX")
    max_upload_mb: float = Field(default=8.0, alias="SHOTSPOT_MAX_UPLOAD_MB")
    rate_limit_per_minute: int = Field(default=20, alias="SHOTSPOT_RATE_LIMIT_PER_MINUTE")
    gps_radius_m: float = Field(default=2000.0, alias="SHOTSPOT_GPS_RADIUS_M")
    # Threads for the model. Match the CPUs the server really gets (Render free: 0.1, so 1);
    # more threads than CPUs makes it much slower, not faster. 0 = let ONNX decide.
    model_threads: int = Field(default=0, alias="SHOTSPOT_MODEL_THREADS")
    # A header the edge in front of us sets to the visitor's address, overwriting
    # anything the visitor sent. On Render that edge is Cloudflare, so
    # "cf-connecting-ip". Measured live: Render's X-Forwarded-For ends with a
    # rotating edge address, so counting hops there doesn't find the visitor.
    # Empty = use proxy_hops below.
    client_ip_header: str = Field(default="", alias="SHOTSPOT_CLIENT_IP_HEADER")
    # Otherwise: how many trusted proxies sit in front of the API. Each appends
    # the address it saw to X-Forwarded-For, so the real client is that many
    # entries from the RIGHT. Entries further left were written by the client
    # and can be faked. 0 = no proxy.
    proxy_hops: int = Field(default=1, ge=0, le=5, alias="SHOTSPOT_PROXY_HOPS")

    supabase_url: str = Field(default="", alias="SUPABASE_URL")
    # Public (publishable) key: /ask searches with it, so Row Level Security applies.
    supabase_anon_key: str = Field(default="", alias="SUPABASE_ANON_KEY")
    # /ask: Groq turns questions into search filters. Empty = /ask is off.
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    ask_per_minute: int = Field(default=6, alias="SHOTSPOT_ASK_PER_MINUTE")
    ask_daily_cap: int = Field(default=1000, alias="SHOTSPOT_ASK_DAILY_CAP")
    supabase_service_role_key: str = Field(default="", alias="SUPABASE_SERVICE_ROLE_KEY")
    # Cloudflare Turnstile secret: with it, /submit, /frame-film and /ask need a
    # "not a bot" token from the browser. Empty = off (ADR-033).
    turnstile_secret_key: str = Field(default="", alias="TURNSTILE_SECRET_KEY")

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return int(self.max_upload_mb * 1024 * 1024)


@lru_cache
def get_settings() -> Settings:
    return Settings()
