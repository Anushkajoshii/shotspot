"""POST /frame-film: "this frame is from <film>", after a confident answer.

Build plan M21 (ADR-031). The visitor's words and the model's evidence become
a proposal in frame_links; only the review queue (make review) can turn one
into a live film-to-spot link.

- Only for a search the model answered, in the last FRAME_TTL_S seconds: the
  frame's embedding waits in memory for that long and nowhere else. The image
  itself is never kept (ADR-010).
- One proposal per search; the title is checked as plain text; a hidden
  "website" field catches bots; 3 every 10 minutes per visitor (the same
  limiter as suggestions); at most DAILY_CAP a day in all.
- The reply is always 204, so nobody can probe which searches exist.
"""

from __future__ import annotations

import logging
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
import numpy as np
from pydantic import BaseModel, Field, field_validator

from api.submissions import plain
from api.upload_log import auth_headers

log = logging.getLogger(__name__)

FRAME_TTL_S = 15 * 60
MAX_WAITING = 2000
DAILY_CAP = 300


class FrameFilmIn(BaseModel):
    upload_id: uuid.UUID
    title: str = Field(min_length=2, max_length=200, description="The film or series")
    website: str | None = Field(default=None, max_length=200, description="Leave empty")

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        v = plain(v, 200)
        if len(v) < 2:
            raise ValueError("too short")
        return v


@dataclass
class Waiting:
    place_key: str
    confidence: float
    model_version: str
    embedding: list[float]
    at: float


class RecentAnswers:
    """Answered searches of the last few minutes, by their random id."""

    def __init__(self, ttl_s: float = FRAME_TTL_S, max_items: int = MAX_WAITING):
        self.ttl_s, self.max_items = ttl_s, max_items
        self._items: OrderedDict[str, Waiting] = OrderedDict()

    def _expire(self, now: float) -> None:
        while self._items:
            key, first = next(iter(self._items.items()))
            if now - first.at <= self.ttl_s and len(self._items) <= self.max_items:
                break
            self._items.pop(key)

    def add(self, upload_id: str, place_key: str, confidence: float, version: str,
            embedding: np.ndarray | None, now: float | None = None) -> None:  # fmt: skip
        now = time.monotonic() if now is None else now
        vec = [] if embedding is None else [round(float(x), 5) for x in np.ravel(embedding)[:2048]]
        self._items[upload_id] = Waiting(place_key, confidence, version, vec, now)
        self._expire(now)

    def take(self, upload_id: str, now: float | None = None) -> Waiting | None:
        """Once only: a second proposal for the same search finds nothing."""
        self._expire(time.monotonic() if now is None else now)
        return self._items.pop(upload_id, None)


class FrameLinkStore:
    def __init__(self, supabase_url: str, service_key: str, daily_cap: int = DAILY_CAP,
                 transport: httpx.AsyncBaseTransport | None = None):  # fmt: skip
        self.enabled = bool(supabase_url and service_key)
        self.daily_cap = daily_cap
        self._day, self._count = "", 0
        self._client = (
            httpx.AsyncClient(
                base_url=f"{supabase_url.rstrip('/')}/rest/v1",
                headers={
                    **auth_headers(service_key),
                    "Content-Type": "application/json",
                    "Prefer": "return=minimal",
                },
                timeout=5.0,
                transport=transport,
            )
            if self.enabled
            else None
        )

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()

    def _take_slot(self) -> bool:
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        if today != self._day:
            self._day, self._count = today, 0
        if self._count >= self.daily_cap:
            return False
        self._count += 1
        return True

    async def propose(self, upload_id: str, w: Waiting, title: str) -> bool:
        if not self._client or not self._take_slot():
            return False
        row = {
            "upload_id": upload_id,
            "place_key": w.place_key,
            "model_version": w.model_version,
            "confidence": round(min(max(w.confidence, 0.0), 1.0), 4),
            "title_text": title,
            "embedding": w.embedding or None,
        }
        try:
            r = await self._client.post("/frame_links", json=row)
            r.raise_for_status()
            return True
        except httpx.HTTPError as err:  # a proposal must never break anything
            log.warning("frame_links insert failed: %s", type(err).__name__)
            return False
