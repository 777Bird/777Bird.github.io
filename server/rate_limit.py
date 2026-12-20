"""Einfacher In-Memory-Rate-Limiter (Sliding Window, thread-sicher)."""

from __future__ import annotations

import math
import threading
import time
from collections import defaultdict, deque

from .errors import ApiError
from .security import seconds_label


class RateLimiter:
    def __init__(self, disabled: bool = False) -> None:
        self.disabled = disabled
        self._lock = threading.Lock()
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, key: str, window: float, now: float) -> deque[float]:
        events = self._events[key]
        cutoff = now - window
        while events and events[0] <= cutoff:
            events.popleft()
        return events

    def _raise(self, retry_after: float) -> None:
        retry = max(1, math.ceil(retry_after))
        raise ApiError(
            429,
            "rate_limited",
            f"Zu viele Versuche. Bitte warte {seconds_label(retry)} und versuche es erneut.",
            headers={"Retry-After": str(retry)},
        )

    def check(self, key: str, limit: int, window: float) -> None:
        if self.disabled or limit <= 0:
            return
        now = time.monotonic()
        with self._lock:
            self._cleanup_occasionally(now)
            events = self._prune(key, window, now)
            if len(events) >= limit:
                retry = window - (now - events[0])
                self._raise(retry)

    def hit(self, key: str, window: float) -> None:
        if self.disabled:
            return
        now = time.monotonic()
        with self._lock:
            events = self._prune(key, window, now)
            events.append(now)

    def check_and_hit(self, key: str, limit: int, window: float) -> None:
        """Prueft das Limit und zaehlt den aktuellen Versuch (auch wenn er scheitert)."""
        if self.disabled or limit <= 0:
            return
        now = time.monotonic()
        with self._lock:
            self._cleanup_occasionally(now)
            events = self._prune(key, window, now)
            if len(events) >= limit:
                retry = window - (now - events[0])
                self._raise(retry)
            events.append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)

    def _cleanup_occasionally(self, now: float) -> None:
        if len(self._events) < 2000:
            return
        stale = [key for key, events in self._events.items() if not events or now - events[-1] > 86400]
        for key in stale:
            self._events.pop(key, None)
