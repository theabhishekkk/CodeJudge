from __future__ import annotations

import math
import time
from collections import defaultdict
from threading import Lock
from typing import DefaultDict


class InMemoryRateLimiter:
    MAX_IDLE_KEYS = 10_000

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
            # Rejected attempts are not recorded, so a blocked client cannot grow its bucket.
            allowed = len(timestamps) < limit
            if allowed:
                timestamps.append(now)
            self._buckets[key] = timestamps
            if len(self._buckets) > self.MAX_IDLE_KEYS:
                self._drop_idle_buckets(now - window)
            retry_after = 0 if allowed else max(1, math.ceil(window - (now - timestamps[0])))
            return allowed, retry_after

    def _drop_idle_buckets(self, cutoff: float) -> None:
        idle = [key for key, values in self._buckets.items() if not values or values[-1] < cutoff]
        for key in idle:
            del self._buckets[key]


rate_limiter = InMemoryRateLimiter()


def check_rate_limit(user_key: str, limit_per_minute: int = 60) -> tuple[bool, int]:
    return rate_limiter.check(user_key, limit_per_minute)
