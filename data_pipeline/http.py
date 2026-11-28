"""A polite HTTP client for public APIs.

Wikidata, Commons and Nominatim are free because people use them kindly.
This client always sends our User-Agent, waits between requests, retries
when the server is busy, and caches JSON answers on disk so we never ask
the same question twice.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path
from typing import Any

import httpx

from data_pipeline.config import CACHE_DIR, get_settings

log = logging.getLogger(__name__)

RETRY_STATUSES = {429, 500, 502, 503, 504}
MAX_WAIT_S = 120


class RateLimitedError(RuntimeError):
    """The server asked us to wait longer than we are willing to sleep."""


class PoliteClient:
    def __init__(
        self,
        min_interval_s: float = 1.0,
        max_retries: int = 4,
        cache_dir: Path | None = CACHE_DIR / "http",
        transport: httpx.BaseTransport | None = None,
        timeout_s: float = 60.0,
    ) -> None:
        self.min_interval_s = min_interval_s
        self.max_retries = max_retries
        self.cache_dir = cache_dir
        self._last_call = 0.0
        self._client = httpx.Client(
            headers={"User-Agent": get_settings().shotspot_user_agent},
            timeout=timeout_s,
            follow_redirects=True,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> PoliteClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _wait_turn(self) -> None:
        gap = time.monotonic() - self._last_call
        if gap < self.min_interval_s:
            time.sleep(self.min_interval_s - gap)
        self._last_call = time.monotonic()

    def _cache_path(self, method: str, url: str, params: dict | None, data: dict | None) -> Path:
        key = json.dumps([method, url, params, data], sort_keys=True, default=str)
        digest = hashlib.sha256(key.encode()).hexdigest()[:32]
        assert self.cache_dir is not None
        return self.cache_dir / digest[:2] / f"{digest}.json"

    def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        for attempt in range(self.max_retries + 1):
            self._wait_turn()
            try:
                resp = self._client.request(method, url, **kwargs)
            except httpx.TransportError as err:
                if attempt == self.max_retries:
                    raise
                log.warning("Network error (%s), retrying", err)
                time.sleep(2**attempt)
                continue
            if resp.status_code in RETRY_STATUSES and attempt < self.max_retries:
                wait = _retry_after(resp, default=2**attempt)
                if wait > MAX_WAIT_S:
                    raise RateLimitedError(
                        f"{resp.url.host} asked us to wait {wait / 60:.0f} minutes. "
                        "Please try again later."
                    )
                log.warning("Server said %s, waiting %.0fs", resp.status_code, wait)
                time.sleep(wait)
                continue
            resp.raise_for_status()
            return resp
        raise RuntimeError("unreachable")

    def get_json(
        self,
        url: str,
        params: dict | None = None,
        method: str = "GET",
        data: dict | None = None,
        use_cache: bool = True,
    ) -> Any:
        path = None
        if use_cache and self.cache_dir is not None:
            path = self._cache_path(method, url, params, data)
            if path.exists():
                return json.loads(path.read_text())
        resp = self.request(method, url, params=params, data=data)
        payload = resp.json()
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(payload))
        return payload

    def download(self, url: str, dest: Path) -> Path:
        if dest.exists() and dest.stat().st_size > 0:
            return dest
        resp = self.request("GET", url)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        tmp.write_bytes(resp.content)
        tmp.replace(dest)
        return dest


def _retry_after(resp: httpx.Response, default: float) -> float:
    try:
        return float(resp.headers.get("Retry-After", default))
    except ValueError:  # an HTTP date instead of seconds
        return default
