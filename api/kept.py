"""Photos people chose to give us, to train the next model.

Off unless the person ticks "Help improve ShotSpot" for that one photo. Then:

  * the photo is re-encoded from its pixels only (at most 1280 px), so no
    EXIF survives: no GPS, no camera serial, no date;
  * it goes to a PRIVATE Supabase Storage bucket that only this server's
    service key can read (no public URL, no policy for visitors);
  * it is named by the search's random upload id, never by anything about
    the person (we don't store IPs or accounts with it);
  * the person can delete it any time from the result page (/forget with the
    upload id, which only their browser has), and everything older than
    RETENTION_DAYS is deleted automatically.

The upload_log row for the same id says what the model answered and whether
the person said it was right; that's the label for retraining. It also records
KEEP_TERMS, the wording the person agreed to: the self-labelling loop
(ml/self_label.py, ADR-023) only uses photos kept under terms 2 or later.
"""

from __future__ import annotations

import io
import logging
from datetime import UTC, datetime, timedelta

import httpx
from PIL import Image

from api.upload_log import auth_headers

log = logging.getLogger(__name__)

BUCKET = "kept_uploads"
MAX_SIDE = 1280
QUALITY = 85
RETENTION_DAYS = 180
# The "Help improve ShotSpot" wording in force. 1: to train the model.
# 2: also, once keypoints confirm the spot, its search fingerprint may join
# the photo search. Raise it whenever the wording promises something new.
KEEP_TERMS = 2
PRUNE_BATCH = 100


def clean_jpeg(img: Image.Image) -> bytes:
    """The picture's pixels as a JPEG, with no metadata at all."""
    small = img.convert("RGB")
    small.thumbnail((MAX_SIDE, MAX_SIDE))
    bare = Image.frombytes("RGB", small.size, small.tobytes())  # pixels only, no info/EXIF
    buf = io.BytesIO()
    bare.save(buf, "JPEG", quality=QUALITY, optimize=True)
    return buf.getvalue()


class KeptPhotos:
    def __init__(
        self, supabase_url: str, service_key: str, transport: httpx.AsyncBaseTransport | None = None
    ):
        self.enabled = bool(supabase_url and service_key)
        self._client = (
            httpx.AsyncClient(
                base_url=f"{supabase_url.rstrip('/')}/storage/v1",
                headers=auth_headers(service_key),
                timeout=10.0,
                transport=transport,
            )
            if self.enabled
            else None
        )

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()

    @staticmethod
    def _path(upload_id: str) -> str:
        return f"{upload_id}.jpg"

    async def save(self, upload_id: str, jpeg: bytes) -> bool:
        if not self._client:
            return False
        try:
            r = await self._client.post(
                f"/object/{BUCKET}/{self._path(upload_id)}",
                content=jpeg,
                headers={"Content-Type": "image/jpeg", "x-upsert": "false"},
            )
            r.raise_for_status()
            return True
        except httpx.HTTPError as err:  # keeping a photo must never break a search
            log.warning("keeping a photo failed: %s", type(err).__name__)
            return False

    async def forget(self, upload_ids: list[str]) -> bool:
        if not self._client or not upload_ids:
            return False
        try:
            r = await self._client.request(
                "DELETE",
                f"/object/{BUCKET}",
                json={"prefixes": [self._path(u) for u in upload_ids]},
            )
            r.raise_for_status()
            return True
        except httpx.HTTPError as err:
            log.warning("deleting kept photos failed: %s", type(err).__name__)
            return False

    async def prune(self, now: datetime | None = None) -> int:
        """Delete photos older than RETENTION_DAYS. Returns how many."""
        if not self._client:
            return 0
        cutoff = (now or datetime.now(UTC)) - timedelta(days=RETENTION_DAYS)
        try:
            r = await self._client.post(
                f"/object/list/{BUCKET}",
                json={
                    "prefix": "",
                    "limit": PRUNE_BATCH,
                    "sortBy": {"column": "created_at", "order": "asc"},
                },
            )
            r.raise_for_status()
        except httpx.HTTPError as err:
            log.warning("listing kept photos failed: %s", type(err).__name__)
            return 0
        old = []
        for obj in r.json():
            made = obj.get("created_at")
            if not made:
                continue
            when = datetime.fromisoformat(made.replace("Z", "+00:00"))
            if when < cutoff:
                old.append(obj["name"].removesuffix(".jpg"))
        if old and await self.forget(old):
            log.info("deleted %d kept photos older than %d days", len(old), RETENTION_DAYS)
            return len(old)
        return 0
