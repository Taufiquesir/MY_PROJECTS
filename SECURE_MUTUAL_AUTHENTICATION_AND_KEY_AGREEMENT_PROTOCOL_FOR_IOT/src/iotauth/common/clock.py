"""Clocks.

Protocols that use timestamps need "the current time". Tests must be able to
control time (to simulate an expired message, or clock skew), so every entity
receives a clock object instead of calling ``time.time()`` directly.
"""
from __future__ import annotations

import time


class SystemClock:
    """Real wall-clock time in integer milliseconds since the Unix epoch."""

    def now_ms(self) -> int:
        return int(time.time() * 1000)


class ManualClock:
    """A clock that only moves when you tell it to (for tests and attacks)."""

    def __init__(self, start_ms: int = 1_700_000_000_000):
        self._t = start_ms

    def now_ms(self) -> int:
        return self._t

    def advance(self, ms: int) -> None:
        self._t += ms

    def set(self, ms: int) -> None:
        self._t = ms


def is_fresh(timestamp_ms: int, now_ms: int, window_ms: int) -> bool:
    """True if ``timestamp_ms`` is within +/- ``window_ms`` of ``now_ms``.

    The window is two-sided: a timestamp far in the *future* is also rejected,
    otherwise an attacker could pre-compute messages that stay valid for a long
    time, and a badly skewed clock would go unnoticed.
    """
    return abs(now_ms - timestamp_ms) <= window_ms
