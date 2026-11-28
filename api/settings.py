"""API settings, read from environment variables (Hugging Face Space secrets in production)."""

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
    max_upload_mb: float = Field(default=8.0, alias="SHOTSPOT_MAX_UPLOAD_MB")
    rate_limit_per_minute: int = Field(default=20, alias="SHOTSPOT_RATE_LIMIT_PER_MINUTE")
    gps_radius_m: float = Field(default=2000.0, alias="SHOTSPOT_GPS_RADIUS_M")
    # Threads for the model. Match the CPUs the server really gets (2 on a free Space);
    # more threads than CPUs makes it much slower, not faster. 0 = let ONNX decide.
    model_threads: int = Field(default=0, alias="SHOTSPOT_MODEL_THREADS")
    # Behind Hugging Face's proxy the real client is in X-Forwarded-For.
    trust_proxy: bool = Field(default=True, alias="SHOTSPOT_TRUST_PROXY")

    supabase_url: str = Field(default="", alias="SUPABASE_URL")
    supabase_service_role_key: str = Field(default="", alias="SUPABASE_SERVICE_ROLE_KEY")

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return int(self.max_upload_mb * 1024 * 1024)


@lru_cache
def get_settings() -> Settings:
    return Settings()
