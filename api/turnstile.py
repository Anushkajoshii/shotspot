"""Cloudflare Turnstile: a "not a bot" check on the writes strangers can make.

Off until TURNSTILE_SECRET_KEY is set (go-live checklist, ADR-033). The
browser sends the widget's one-time token in the X-Turnstile-Token header; we
ask Cloudflare whether it's real, for this visitor, once. Free on any plan.
"""

from __future__ import annotations

import logging

import httpx

log = logging.getLogger(__name__)

VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
HEADER = "X-Turnstile-Token"
MAX_TOKEN = 2048  # Cloudflare's own limit


class Turnstile:
    def __init__(self, secret: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.enabled = bool(secret)
        self._secret = secret
        self._client = httpx.AsyncClient(timeout=5.0, transport=transport) if secret else None

    async def passes(self, token: str | None, remote_ip: str | None) -> bool:
        """True when the check is off, or Cloudflare accepts the token.
        False on a missing, too long or refused token, and when Cloudflare
        can't be reached: writes fail closed."""
        if not self.enabled:
            return True
        if not token or len(token) > MAX_TOKEN or self._client is None:
            return False
        data = {"secret": self._secret, "response": token}
        if remote_ip:
            data["remoteip"] = remote_ip
        try:
            resp = await self._client.post(VERIFY_URL, data=data)
            resp.raise_for_status()
            answer = resp.json()
        except (httpx.HTTPError, ValueError) as err:
            log.warning("turnstile unreachable: %s", type(err).__name__)
            return False
        if not answer.get("success"):
            log.info("turnstile refused: %s", ",".join(answer.get("error-codes") or []))
            return False
        return True

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
