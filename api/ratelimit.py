"""A small in-memory rate limiter: N requests per client per minute.

Client addresses are hashed with a random per-process salt before they are
used as keys, so raw IP addresses are never kept, not even in memory.
One process is enough for the free Space; with several servers this would
move to Redis.
"""

from __future__ import annotations

import hashlib
import secrets
import threading
import time
from collections import deque


class RateLimiter:
    def __init__(self, per_minute: int, window_s: float = 60.0, max_clients: int = 50_000):
        self.per_minute = per_minute
        self.window_s = window_s
        self.max_clients = max_clients
        self._salt = secrets.token_bytes(16)
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _key(self, client: str) -> str:
        return hashlib.blake2b(client.encode(), key=self._salt, digest_size=16).hexdigest()

    def check(self, client: str, now: float | None = None) -> tuple[bool, int]:
        """Record a request. Returns (allowed, seconds until the client may retry)."""
        now = time.monotonic() if now is None else now
        key = self._key(client)
        with self._lock:
            if len(self._hits) > self.max_clients:
                self._prune(now)
            q = self._hits.setdefault(key, deque())
            while q and now - q[0] >= self.window_s:
                q.popleft()
            if len(q) >= self.per_minute:
                return False, max(1, int(self.window_s - (now - q[0])) + 1)
            q.append(now)
            return True, 0

    def _prune(self, now: float) -> None:
        for k in [k for k, q in self._hits.items() if not q or now - q[-1] >= self.window_s]:
            del self._hits[k]
