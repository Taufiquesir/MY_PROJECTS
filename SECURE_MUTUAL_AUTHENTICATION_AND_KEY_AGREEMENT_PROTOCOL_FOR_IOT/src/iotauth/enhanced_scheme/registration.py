"""Phase 3 - Node registration (over a secure channel, before deployment).

    node -> BS : ID_i, role_i, Q_i
    BS         : epoch_i = 0
                 RS_i = H("MAKA-RS", ID_BS, x_BS, ID_i, role_i, Q_i, epoch_i)
                 store record {ID_i, role_i, Q_i, epoch_i, revoked = False}
    BS -> node : RS_i, epoch_i, ID_BS, P_BS

Notes
* The BS stores only *public* data. It recomputes RS_i from x_BS when needed,
  so a leak of the BS database does not leak node secrets.
* role is inside the hash, so a sensor's RS can never pass as a cluster
  head's (no role confusion).
* epoch changes on key update, which changes RS_i (old secret becomes useless).
"""
from __future__ import annotations

from dataclasses import dataclass

from ..common.crypto import H
from ..common.clock import SystemClock
from .initialization import SystemParams, initialize_base_station
from .key_generation import generate_node_keypair

ROLE_SN = "SN"
ROLE_CH = "CH"


@dataclass
class NodeRecord:
    """What the BS remembers about a node (public information only)."""

    node_id: str
    role: str
    q: bytes
    epoch: int = 0
    revoked: bool = False


@dataclass
class Credentials:
    """What a node stores after registration (keep in tamper-resistant memory)."""

    node_id: str
    role: str
    rs: bytes
    epoch: int
    bs_id: str
    bs_public: bytes


def derive_rs(x_bs: bytes, bs_id: str, rec: NodeRecord) -> bytes:
    """RS_i = H("MAKA-RS", ID_BS, x_BS, ID_i, role_i, Q_i, epoch_i). ``x_bs`` = 32-byte private scalar."""
    return H("MAKA-RS", bs_id, x_bs, rec.node_id, rec.role, rec.q, rec.epoch)


def provision_enhanced_network(sn_ids=("SN-1",), ch_ids=("CH-1",), clock=None, params: SystemParams | None = None):
    """Run phases 1-3 for a small network; returns (bs, {id: ch}, {id: sn})."""
    from .authentication import BaseStation, ClusterHead, SensorNode  # local import: avoid a cycle

    clock = clock or SystemClock()
    params = params or SystemParams()
    bs = BaseStation(initialize_base_station(), params, clock)
    chs, sns = {}, {}
    for cid in ch_ids:
        kp = generate_node_keypair()
        chs[cid] = ClusterHead(kp, bs.register(cid, ROLE_CH, kp.public_bytes), params, clock)
    for sid in sn_ids:
        kp = generate_node_keypair()
        sns[sid] = SensorNode(kp, bs.register(sid, ROLE_SN, kp.public_bytes), params, clock)
    return bs, chs, sns
