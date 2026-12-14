"""Phase 2 - Key generation.

Every node (cluster head or sensor) creates its own long-term ECC key pair
(d_i, Q_i = d_i * G). The private key d_i never leaves the node. Q_i is bound
into the registration secret, and d_i signs key-update requests, so stealing
RS_i alone is not enough to take over a node's identity permanently.

Per-session *ephemeral* key pairs (r, R = r*G) are also created here; they are
used once for ECDH and then destroyed (this gives forward secrecy).
"""
from __future__ import annotations

from ..common.crypto import ECKeyPair


def generate_node_keypair() -> ECKeyPair:
    return ECKeyPair.generate()


def generate_ephemeral() -> ECKeyPair:
    return ECKeyPair.generate()
