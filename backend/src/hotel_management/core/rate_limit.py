from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from collections.abc import Hashable


class SlidingWindowRateLimiter:
    def __init__(self, *, limit: int, window_seconds: int) -> None:
        if limit < 1 or window_seconds < 1:
            raise ValueError("Rate-limit values must be positive.")
        self.limit = limit
        self.window_seconds = window_seconds
        self._attempts: dict[Hashable, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def is_allowed(self, key: Hashable) -> bool:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            attempts = self._attempts[key]
            while attempts and attempts[0] <= cutoff:
                attempts.popleft()
            if len(attempts) >= self.limit:
                return False
            attempts.append(now)
            return True


login_rate_limiter = SlidingWindowRateLimiter(limit=5, window_seconds=300)
contact_rate_limiter = SlidingWindowRateLimiter(limit=5, window_seconds=3600)
