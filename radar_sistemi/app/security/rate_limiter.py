"""
app/security/rate_limiter.py — a REUSABLE
component for Brute Force Protection (per-IP limiting) + API Rate
Limiting.

A simple, in-process "sliding window" counter (should be replaced with a
Redis-based version for a distributed system — see docs/security.md).
`AuthenticationService.login()` applies this REGARDLESS OF each admin
account, ONLY based on the sending IP — so the "100 different usernames
attempted from one IP" scenario (a case per-account lockout CANNOT CATCH)
is also blocked.

**CAPTCHA readiness**: real CAPTCHA verification (e.g. hCaptcha/
reCAPTCHA) requires an external service integration and is NOT in scope
for this prototype — `should_require_captcha()` ONLY signals "this IP has
already failed N times, the UI should show a CAPTCHA", it does NOT
PERFORM the verification ITSELF.
"""
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict


class RateLimiter:
    """If there are more than `max_events` calls to `record()` within
    `window_seconds`, `is_allowed()` returns `False`. Thread-safe (can be
    called in parallel from worker/HTTP threads)."""

    def __init__(self, max_events: int, window_seconds: int):
        self.max_events = max_events
        self.window_seconds = window_seconds
        self._events: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def record(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            dq = self._events[key]
            dq.append(now)
            self._evict_old(dq, now)

    def is_allowed(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            dq = self._events[key]
            self._evict_old(dq, now)
            return len(dq) < self.max_events

    def count(self, key: str) -> int:
        now = time.monotonic()
        with self._lock:
            dq = self._events[key]
            self._evict_old(dq, now)
            return len(dq)

    def reset(self, key: str) -> None:
        with self._lock:
            self._events.pop(key, None)

    def _evict_old(self, dq: Deque[float], now: float) -> None:
        while dq and now - dq[0] > self.window_seconds:
            dq.popleft()


def should_require_captcha(attempt_count: int, threshold: int) -> bool:
    return attempt_count >= threshold
