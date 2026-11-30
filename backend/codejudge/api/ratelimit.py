from __future__ import annotations

import time
from collections import defaultdict
from threading import Lock
from typing import DefaultDict


class InMemoryRateLimiter:
    def __init__(self, limit_per_minute: int = 60):
        self.limit = limit_per_minute
        self._buckets: DefaultDict[str, list[float]] = defaultdict(list)
        self._lock = Lock()

    def check(self, key: str, limit_per_minute: int | None = None) -> tuple[bool, int]:
        limit = self.limit if limit_per_minute is None else limit_per_minute
        with self._lock:
            now = time.time()
            window = 60
            timestamps = [ts for ts in self._buckets[key] if now - ts < window]
            timestamps.append(now)
            self._buckets[key] = timestamps
            allowed = len(timestamps) <= limit
            retry_after = max(0, int(window - (now - timestamps[0]))) if not allowed else 0
            return allowed, retry_after


rate_limiter = InMemoryRateLimiter()


def check_rate_limit(user_key: str, limit_per_minute: int = 60) -> tuple[bool, int]:
    return rate_limiter.check(user_key, limit_per_minute)
