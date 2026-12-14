"""Replay cache: remembers recently accepted messages.

A timestamp window alone does not stop replay: an attacker can resend a
captured message *inside* the window (e.g. 50 ms after the original). So the
receiver also remembers a fingerprint of every message it accepted while that
message could still be fresh, and refuses a second copy.

Memory is bounded because an entry only needs to live as long as the
timestamp window: after that, the timestamp check alone rejects the message.
A hard ``max_entries`` cap protects against an attacker flooding the cache.
"""
from __future__ import annotations

from collections import OrderedDict


class ReplayCache:
    def __init__(self, window_ms: int, max_entries: int = 10_000):
        self.window_ms = window_ms
        self.max_entries = max_entries
        self._seen: "OrderedDict[bytes, int]" = OrderedDict()  # fingerprint -> expiry

    def _purge(self, now_ms: int) -> None:
        # Entries are inserted roughly in time order, so expired ones sit at the
        # front. An expired entry stuck behind a newer one just lives a little
        # longer: that costs memory, never security.
        while self._seen:
            fp, expiry = next(iter(self._seen.items()))
            if expiry > now_ms:
                break
            self._seen.popitem(last=False)

    def check_and_add(self, fingerprint: bytes, timestamp_ms: int, now_ms: int) -> bool:
        """Return True if new (and remember it); False if it is a replay."""
        self._purge(now_ms)
        if fingerprint in self._seen:
            return False
        if len(self._seen) >= self.max_entries:
            # Cache full of still-valid entries: refuse rather than forget,
            # because forgetting would silently re-open the replay window.
            raise OverflowError("replay cache full")
        # keep it until the timestamp can no longer pass the freshness check
        self._seen[fingerprint] = timestamp_ms + 2 * self.window_ms
        return True

    def __len__(self) -> int:
        return len(self._seen)
