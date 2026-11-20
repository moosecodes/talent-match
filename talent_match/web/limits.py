"""Access codes and in-memory rate limits (single-process deployment)."""

from __future__ import annotations

import hmac
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone


class SlidingWindow:
    """At most `limit` hits per `window` seconds for each key."""

    def __init__(self, limit: int, window: float, clock=time.monotonic):
        self.limit = limit
        self.window = window
        self.clock = clock
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def _trim(self, key: str, now: float) -> deque:
        hits = self._hits[key]
        while hits and now - hits[0] >= self.window:
            hits.popleft()
        return hits

    def allowed(self, key: str) -> bool:
        with self._lock:
            return len(self._trim(key, self.clock())) < self.limit

    def hit(self, key: str) -> None:
        with self._lock:
            now = self.clock()
            self._trim(key, now).append(now)

    def retry_after(self, key: str) -> int:
        with self._lock:
            hits = self._trim(key, self.clock())
            if len(hits) < self.limit:
                return 0
            return max(1, int(self.window - (self.clock() - hits[0])) + 1)


class DailyCounter:
    """Counts events per UTC day."""

    def __init__(self, limit: int, today=lambda: datetime.now(timezone.utc).date()):
        self.limit = limit
        self.today = today
        self._day = None
        self._count = 0
        self._lock = threading.Lock()

    def _roll(self):
        day = self.today()
        if day != self._day:
            self._day, self._count = day, 0

    def remaining(self) -> int:
        with self._lock:
            self._roll()
            return max(0, self.limit - self._count)

    def take(self) -> bool:
        with self._lock:
            self._roll()
            if self._count >= self.limit:
                return False
            self._count += 1
            return True


def code_is_valid(candidate: str | None, codes: list[str]) -> bool:
    if not candidate or not codes:
        return False
    given = candidate.strip().encode()
    # Compare against every code so timing doesn't reveal which one matched
    matches = [hmac.compare_digest(given, c.encode()) for c in codes]
    return any(matches)
