"""Write one row per search to Supabase's upload_log, and record thumbs up/down.

Only the model version, top answer, confidence, latency, feedback and whether
the person chose to give us the photo (api/kept.py) are stored. Never GPS,
never the IP (ADR-010). If Supabase isn't
configured, logging is simply switched off.
"""

from __future__ import annotations

import logging

import httpx

log = logging.getLogger(__name__)


def auth_headers(key: str) -> dict[str, str]:
    """Supabase's newer keys (sb_secret_..., sb_publishable_...) go in the apikey
    header only; legacy JWT keys also go in Authorization: Bearer."""
    if key.startswith("eyJ"):
        return {"apikey": key, "Authorization": f"Bearer {key}"}
    return {"apikey": key}


class UploadLog:
    def __init__(
        self, supabase_url: str, service_key: str, transport: httpx.AsyncBaseTransport | None = None
    ):
        self.enabled = bool(supabase_url and service_key)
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

    async def record(
        self,
        upload_id: str,
        model_version: str,
        place_key: str | None,
        confidence: float,
        abstained: bool,
        latency_ms: int,
        kept: bool = False,
        keep_terms: int | None = None,
    ) -> None:
        if not self._client:
            return
        row = {
            "id": upload_id,
            "model_version": model_version,
            "top1_place_key": place_key,
            "confidence": round(confidence, 4),
            "abstained": abstained,
            "latency_ms": latency_ms,
            "kept": kept,
        }
        if kept and keep_terms:
            row["keep_terms"] = keep_terms
        try:
            r = await self._client.post("/upload_log", json=row)
            r.raise_for_status()
        except httpx.HTTPError as err:  # logging must never break a search
            log.warning("upload_log insert failed: %s", type(err).__name__)

    async def feedback(self, upload_id: str, correct: bool) -> bool:
        """Returns False if logging is off or the row doesn't exist."""
        if not self._client:
            return False
        try:
            r = await self._client.patch(
                "/upload_log",
                params={"id": f"eq.{upload_id}", "feedback": "is.null"},
                json={"feedback": correct},
                headers={"Prefer": "return=representation"},
            )
            r.raise_for_status()
            return bool(r.json())
        except httpx.HTTPError as err:
            log.warning("feedback update failed: %s", type(err).__name__)
            return False

    async def unkeep(self, upload_id: str) -> None:
        """The person deleted the photo they gave us."""
        if not self._client:
            return
        try:
            r = await self._client.patch(
                "/upload_log", params={"id": f"eq.{upload_id}"}, json={"kept": False}
            )
            r.raise_for_status()
        except httpx.HTTPError as err:
            log.warning("unkeep update failed: %s", type(err).__name__)

    async def hint(self, upload_id: str, place: str) -> None:
        """Where a kept photo really is, in the person's words. Once per photo."""
        if not self._client:
            return
        try:
            r = await self._client.patch(
                "/upload_log",
                params={"id": f"eq.{upload_id}", "kept": "is.true", "place_hint": "is.null"},
                json={"place_hint": place},
            )
            r.raise_for_status()
        except httpx.HTTPError as err:
            log.warning("hint update failed: %s", type(err).__name__)
