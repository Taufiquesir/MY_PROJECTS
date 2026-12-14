"""Run a complete handshake in memory, with an optional attacker "tap".

In the Dolev-Yao model the attacker *is* the network: every message passes
through them. ``tap(label, msg)`` is called for every message in flight and
returns the message to deliver (the same one, a modified copy, or a
replacement). Attack scripts use taps to record, modify and replay traffic.
"""
from __future__ import annotations

import copy
from typing import Callable, Optional

Tap = Optional[Callable[[str, dict], dict]]


def _pass(tap: Tap, label: str, msg: dict) -> dict:
    return tap(label, copy.deepcopy(msg)) if tap else msg


def old_handshake(bs, ch, sn, tap: Tap = None) -> None:
    o1 = _pass(tap, "O1 SN->CH", sn.start_join())
    o2 = _pass(tap, "O2 CH->BS", ch.on_o1(o1))
    o3 = _pass(tap, "O3 BS->CH", bs.on_o2(o2))
    o4 = _pass(tap, "O4 CH->SN", ch.on_o3(o3))
    sn.on_o4(o4)


def enhanced_handshake(bs, ch, sn, tap: Tap = None) -> dict:
    m1 = _pass(tap, "M1 SN->CH", sn.start_auth(ch.id))
    m2 = _pass(tap, "M2 CH->BS", ch.on_m1(m1))
    m3 = _pass(tap, "M3 BS->CH", bs.on_m2(m2))
    m4 = _pass(tap, "M4 CH->SN", ch.on_m3(m3))
    m5 = _pass(tap, "M5 SN->CH", sn.on_m4(m4))
    return ch.on_m5(m5)


def record(store: list) -> Callable[[str, dict], dict]:
    """A passive tap that stores (label, message) pairs: an eavesdropper."""
    def _tap(label: str, msg: dict) -> dict:
        store.append((label, copy.deepcopy(msg)))
        return msg
    return _tap
