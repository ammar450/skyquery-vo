"""Bounded, expiring in-memory store of recent query results.

Results are kept only so that the browser can download exports and bundles
for a query it has just run.  Nothing is persisted to disk.
"""

from __future__ import annotations

import time
from collections import OrderedDict
from threading import Lock

from skyquery_vo import QueryResult


class ResultStore:
    def __init__(self, maxsize: int, ttl_seconds: float) -> None:
        self.maxsize = maxsize
        self.ttl = ttl_seconds
        self._data: OrderedDict[str, tuple[float, QueryResult]] = OrderedDict()
        self._lock = Lock()

    def put(self, result: QueryResult) -> str:
        key = result.provenance.query_id
        with self._lock:
            self._data[key] = (time.monotonic(), result)
            self._data.move_to_end(key)
            self._evict()
        return key

    def get(self, key: str) -> QueryResult | None:
        with self._lock:
            self._evict()
            item = self._data.get(key)
            return item[1] if item else None

    def __len__(self) -> int:
        return len(self._data)

    def _evict(self) -> None:
        now = time.monotonic()
        for k in [k for k, (t, _) in self._data.items() if now - t > self.ttl]:
            del self._data[k]
        while len(self._data) > self.maxsize:
            self._data.popitem(last=False)


class RateLimiter:
    """Sliding-window limiter: at most ``limit`` events per ``window`` seconds per key."""

    def __init__(self, limit: int, window: float = 60.0, max_keys: int = 10_000) -> None:
        self.limit = limit
        self.window = window
        self.max_keys = max_keys
        self._events: OrderedDict[str, list[float]] = OrderedDict()
        self._lock = Lock()

    def check(self, key: str) -> float | None:
        """Record an event; return ``None`` if allowed, else seconds until allowed."""
        now = time.monotonic()
        with self._lock:
            events = [t for t in self._events.get(key, []) if now - t < self.window]
            if len(events) >= self.limit:
                self._events[key] = events
                return self.window - (now - events[0])
            events.append(now)
            self._events[key] = events
            self._events.move_to_end(key)
            while len(self._events) > self.max_keys:
                self._events.popitem(last=False)
            return None
