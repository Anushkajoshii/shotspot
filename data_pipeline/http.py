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
logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per request is too noisy

RETRY_STATUSES = {429, 500, 502, 503, 504}
MAX_WAIT_S = 120


class RateLimitedError(RuntimeError):
    """The server asked us to wait longer than we are willing to sleep."""


class PoliteClient:
    def __init__(
        self,
        min_interval_s: float = 1.0,
        max_retries: int = 4,
        backoff_base_s: float = 1.0,
        cache_dir: Path | None = CACHE_DIR / "http",
        transport: httpx.BaseTransport | None = None,
        timeout_s: float = 60.0,
        headers: dict[str, str] | None = None,
        auth_host: str | None = None,
    ) -> None:
        # Secret headers (API tokens) go ONLY to `auth_host`. Any other host,
        # e.g. Wikipedia when the client is also used for Groq, never sees them.
        if headers and not auth_host:
            raise ValueError("Secret headers need auth_host: the one host allowed to receive them.")
        self._auth_headers = dict(headers or {})
        self._auth_host = auth_host
        self.min_interval_s = min_interval_s
        self.max_retries = max_retries
        self.backoff_base_s = backoff_base_s
        self.cache_dir = cache_dir
        self._last_call = 0.0
        self.blocked_until: dict[str, float] = {}  # host -> time we may ask again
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

    def wait_needed(self, host: str) -> float:
        """Seconds until `host` said we may ask again (0 if not blocked)."""
        return max(0.0, self.blocked_until.get(host, 0.0) - time.monotonic())

    def request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        host = httpx.URL(url).host
        if (left := self.wait_needed(host)) > 0:
            # Don't even ask: the server told us to wait.
            raise RateLimitedError(f"{host} asked us to wait {left / 60:.0f} more minutes.")
        for attempt in range(self.max_retries + 1):
            self._wait_turn()
            try:
                if self._auth_headers and host == self._auth_host:
                    # Per request, never part of the cache key or the logs.
                    kwargs["headers"] = {**kwargs.get("headers", {}), **self._auth_headers}
                resp = self._client.request(method, url, **kwargs)
            except httpx.TransportError as err:
                if attempt == self.max_retries:
                    raise
                log.warning("Network error (%s), retrying", err)
                time.sleep(self.backoff_base_s * 3**attempt)
                continue
            if resp.status_code in RETRY_STATUSES and attempt < self.max_retries:
                wait = _retry_after(resp, default=self.backoff_base_s * 3**attempt)
                if wait > MAX_WAIT_S:
                    self.blocked_until[host] = time.monotonic() + wait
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
        for attempt in range(self.max_retries + 1):
            resp = self.request(method, url, params=params, data=data)
            try:
                # strict=False: some Wikidata labels contain raw control characters
                payload = json.loads(resp.text, strict=False)
                break
            except json.JSONDecodeError:
                # Wikidata cuts long answers off mid-way when a query runs out
                # of time, still with status 200. Ask again; never cache it.
                if attempt == self.max_retries:
                    raise
                log.warning("Got a cut-off answer from %s, asking again", httpx.URL(url).host)
                time.sleep(self.backoff_base_s * 3**attempt)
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
