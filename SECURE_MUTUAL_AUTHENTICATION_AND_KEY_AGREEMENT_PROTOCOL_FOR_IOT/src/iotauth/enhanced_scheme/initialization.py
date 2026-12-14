"""Phase 1 - Initialization.

The base station (BS, the trusted gateway) fixes the public system parameters
and creates its long-term master key pair:

    curve E = NIST P-256, generator G, hash H = SHA-256
    x_BS  random scalar (secret, never leaves the BS)
    P_BS = x_BS * G      (public, given to every node at registration)

x_BS is used (a) to derive every node's registration secret RS_i, so the BS
does not need to store those secrets, and (b) to sign revocation notices.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..common.crypto import ECKeyPair


@dataclass(frozen=True)
class SystemParams:
    bs_id: str = "BS"
    curve: str = "secp256r1"
    hash: str = "sha256"
    window_ms: int = 2_000          # DeltaT: max allowed |now - timestamp|
    max_pending_per_ch: int = 256   # half-open handshakes a CH keeps
    session_max_messages: int = 1_000_000   # rekey before the GCM counter gets large
    session_lifetime_ms: int = 24 * 3600 * 1000


def initialize_base_station() -> ECKeyPair:
    """Generate (x_BS, P_BS)."""
    return ECKeyPair.generate()
