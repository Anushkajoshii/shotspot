"""POST /submit: a visitor suggests a filming spot ("I know a spot!").

Suggestions wait in the review queue (make review); nothing reaches the site
until a person approves it. The API is the only way in (migration 0011 took
away direct inserts), so these protections can't be skipped:

- every field is checked: lengths, plain text only, links must be https;
- each visitor may send 3 suggestions every 10 minutes, and at most 300 a
  day are accepted in total;
- a hidden "website" field that people never see: bots fill it in, and
  their suggestions are quietly dropped (they get the same reply).

Stored: the suggestion and when it arrived. Never the IP address.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from datetime import UTC, datetime

import httpx
from pydantic import BaseModel, Field, field_validator

from api.upload_log import auth_headers

log = logging.getLogger(__name__)


def plain(value: str, max_len: int) -> str:
    """Single-line plain text: no control characters (they could hide text in
    the review terminal), no markup, collapsed spaces."""
    value = "".join(ch for ch in value if unicodedata.category(ch)[0] != "C" or ch in "\n\t")
    value = " ".join(value.split())
    if re.search(r"[<>{}`]", value):
        raise ValueError("plain text only")
    if len(value) > max_len:
        raise ValueError("too long")
    return value


class SubmissionIn(BaseModel):
    production: str = Field(min_length=1, max_length=200, description="Film, series or video title")
    place: str = Field(min_length=1, max_length=200, description="Where it was filmed")
    city: str | None = Field(default=None, max_length=60)
    link: str | None = Field(default=None, max_length=500, description="A source, https only")
    note: str | None = Field(default=None, max_length=1000)
    website: str | None = Field(default=None, max_length=200, description="Leave empty")

    @field_validator("production", "place")
    @classmethod
    def _required(cls, v: str) -> str:
        v = plain(v, 200)
        if len(v) < 2:
            raise ValueError("too short")
        return v

    @field_validator("city")
    @classmethod
    def _city(cls, v: str | None) -> str | None:
        return (plain(v, 60) or None) if v else None

    @field_validator("note")
    @classmethod
    def _note(cls, v: str | None) -> str | None:
        return (plain(v, 1000) or None) if v else None

    @field_validator("link")
    @classmethod
    def _link(cls, v: str | None) -> str | None:
        if not v or not v.strip():
            return None
        v = v.strip()
        if not re.fullmatch(r"https://[^\s<>\"'`{}]+", v):
            raise ValueError("link must start with https://")
        return v

    def is_bot(self) -> bool:
        return bool(self.website and self.website.strip())


class SubmissionOut(BaseModel):
    status: str = "received"


class SubmissionsUnavailableError(RuntimeError):
    pass


class SubmissionStore:
    def __init__(
        self,
        supabase_url: str,
        service_key: str,
        daily_cap: int = 300,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.enabled = bool(supabase_url and service_key)
        self.daily_cap = daily_cap
        self._day, self._count = "", 0
        self._client = httpx.AsyncClient(
            base_url=f"{supabase_url.rstrip('/')}/rest/v1",
            headers={
                **auth_headers(service_key),
                "Content-Type": "application/json",
                "Prefer": "return=minimal",
            },
            timeout=5.0,
            transport=transport,
        )

    async def close(self) -> None:
        await self._client.aclose()

    def _take_slot(self) -> bool:
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        if today != self._day:
            self._day, self._count = today, 0
        if self._count >= self.daily_cap:
            return False
        self._count += 1
        return True

    async def add(self, s: SubmissionIn) -> None:
        if not self.enabled:
            raise SubmissionsUnavailableError("not_configured")
        if s.is_bot():
            log.info("submit: dropped a bot submission")
            return
        if not self._take_slot():
            raise SubmissionsUnavailableError("daily_cap")
        row = {
            "production_text": s.production,
            "place_text": s.place,
            "city": s.city,
            "link": s.link,
            "note": s.note,
            "status": "pending",
            "origin": "visitor",
        }
        try:
            resp = await self._client.post("/submissions", json=row)
            resp.raise_for_status()
        except httpx.HTTPError as err:
            log.warning("submit: could not store (%s)", type(err).__name__)
            raise SubmissionsUnavailableError("database") from err
