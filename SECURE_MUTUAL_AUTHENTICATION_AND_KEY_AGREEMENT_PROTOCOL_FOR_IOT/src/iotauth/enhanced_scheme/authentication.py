"""Phase 4 - Node authentication (and the entities that run it).

Message flow (T = timestamp in ms, R = r*G ephemeral point, || = encode()):

 M1  SN -> CH : ID_SN, ID_CH, T1, R_SN, mac1 = MAC(RS_SN, M1 | ID_SN | ID_CH | T1 | R_SN)
 M2  CH -> BS : ID_CH, T2, R_CH, M1,   mac2 = MAC(RS_CH, M2 | ID_CH | T2 | R_CH | M1 fields)
 M3  BS -> CH : ID_SN, ID_CH, T3, auth_CH, auth_SN
                auth_CH = MAC(RS_CH, M3-CH | ID_BS | ID_CH | ID_SN | R_SN | R_CH | T2 | T3)
                auth_SN = MAC(RS_SN, M3-SN | ID_BS | ID_SN | ID_CH | R_SN | R_CH | T1 | T3)
 M4  CH -> SN : ID_CH, ID_SN, R_CH, T3, auth_SN, T4, conf_CH = MAC(K_conf, M4-CONF | ID_CH | ID_SN | T4)
 M5  SN -> CH : ID_SN, ID_CH, T4, conf_SN = MAC(K_conf, M5-CONF | ID_SN | ID_CH | T4)

Who authenticates whom
 * BS authenticates SN (mac1) and CH (mac2).
 * CH authenticates SN through BS (auth_CH says "BS checked SN and R_SN").
 * SN authenticates CH through BS (auth_SN says "BS checked CH and R_CH",
   and it contains SN's own T1 and R_SN, so it cannot be an old answer).
 * conf_CH / conf_SN prove both sides hold the same session key.

Every receiver runs the CHEAP checks first (timestamp, known ID, HMAC) and
only then the EXPENSIVE ones (EC point validation, ECDH). Forged or replayed
requests are therefore rejected before costing any ECC work: DoS resistance.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..common.clock import is_fresh
import hmac

from ..common.crypto import ECKeyPair, H, load_point
from ..common.errors import AuthenticationError, FreshnessError, ResourceError, StateError
from ..common.replay_cache import ReplayCache
from ..common.wire import field as fld
from . import messages as fm
from .initialization import SystemParams
from .key_generation import generate_ephemeral
from .registration import ROLE_CH, ROLE_SN, Credentials, NodeRecord, derive_rs
from .secure_channel import SecureChannel
from .session_key import derive_session_keys


def _require_fresh(t: int, now: int, window: int, what: str) -> None:
    if not is_fresh(t, now, window):
        raise FreshnessError("stale-timestamp", f"{what}: |{now} - {t}| > {window} ms")


@dataclass
class Stats:
    ecc_ops: int = 0          # point validations, key generations, ECDH, signatures
    states_allocated: int = 0
    rejected: int = 0


# =============================================================== Base station
class BaseStation:
    def __init__(self, master: ECKeyPair, params: SystemParams, clock):
        self.master = master
        self._x = master.private_scalar_bytes()   # cached: extracting it is slow (~0.1 ms)
        self.params = params
        self.clock = clock
        self.registry: dict[str, NodeRecord] = {}
        self.replay = ReplayCache(params.window_ms)
        self.stats = Stats()

    @property
    def public(self) -> bytes:
        return self.master.public_bytes

    # ---- Phase 3
    def register(self, node_id: str, role: str, q: bytes) -> Credentials:
        if role not in (ROLE_SN, ROLE_CH):
            raise ValueError("role must be SN or CH")
        if node_id in self.registry:
            raise ValueError(f"{node_id} already registered")
        load_point(q)  # reject garbage public keys at registration time
        rec = NodeRecord(node_id, role, q)
        self.registry[node_id] = rec
        return Credentials(node_id, role, self.rs_of(rec), rec.epoch, self.params.bs_id, self.public)

    def rs_of(self, rec: NodeRecord) -> bytes:
        return derive_rs(self._x, self.params.bs_id, rec)

    def _active(self, node_id: str, role: str) -> NodeRecord:
        rec = self.registry.get(node_id)
        if rec is None:
            raise AuthenticationError("unknown-node", node_id)
        if rec.role != role:
            raise AuthenticationError("wrong-role", f"{node_id} is {rec.role}, not {role}")
        if rec.revoked:
            raise AuthenticationError("revoked", node_id)
        return rec

    # ---- Phase 4
    def on_m2(self, m2: dict) -> dict:
        try:
            return self._on_m2(m2)
        except Exception:
            self.stats.rejected += 1
            raise

    def _on_m2(self, m2: dict) -> dict:
        now = self.clock.now_ms()
        w = self.params.window_ms
        id_ch, t2, r_ch, tag2 = fld(m2, "id_ch", str), fld(m2, "t2", int), fld(m2, "r_ch", bytes), fld(m2, "mac2", bytes)
        m1 = fld(m2, "m1", dict)
        id_sn, id_ch1, t1, r_sn, tag1 = (fld(m1, "id_sn", str), fld(m1, "id_ch", str), fld(m1, "t1", int),
                                        fld(m1, "r_sn", bytes), fld(m1, "mac1", bytes))
        # 1. cheap: freshness of CH's request
        _require_fresh(t2, now, w, "T2")
        # 2. cheap: CH is registered, is a CH, not revoked; and SN addressed this CH
        rec_ch = self._active(id_ch, ROLE_CH)
        if id_ch1 != id_ch:
            raise AuthenticationError("ch-mismatch", "M1 was addressed to another cluster head")
        rs_ch = self.rs_of(rec_ch)
        # 3. cheap: CH's MAC
        if not fm_ok(fm.mac2, rs_ch, tag2, id_ch, t2, r_ch, id_sn, t1, r_sn, tag1):
            raise AuthenticationError("bad-mac2", id_ch)
        # 4. SN's part
        _require_fresh(t1, now, w, "T1")
        rec_sn = self._active(id_sn, ROLE_SN)
        rs_sn = self.rs_of(rec_sn)
        if not fm_ok(fm.mac1, rs_sn, tag1, id_sn, id_ch, t1, r_sn):
            raise AuthenticationError("bad-mac1", id_sn)
        # 5. replay cache: only AFTER the MACs verified, so forgeries cannot fill it
        try:
            if not self.replay.check_and_add(H("M1", id_sn, tag1), t1, now):
                raise FreshnessError("replayed-m1", id_sn)
            if not self.replay.check_and_add(H("M2", id_ch, tag2), t2, now):
                raise FreshnessError("replayed-m2", id_ch)
        except OverflowError:
            raise ResourceError("replay-cache-full") from None
        # 6. expensive (only for authenticated requests): validate both points
        load_point(r_sn)
        load_point(r_ch)
        self.stats.ecc_ops += 2
        t3 = now
        bs_id = self.params.bs_id
        return {
            "type": "M3", "id_sn": id_sn, "id_ch": id_ch, "t3": t3, "sid": session_handle(id_sn, tag1),
            "auth_ch": fm.auth_ch(rs_ch, bs_id, id_ch, id_sn, r_sn, r_ch, t2, t3),
            "auth_sn": fm.auth_sn(rs_sn, bs_id, id_sn, id_ch, r_sn, r_ch, t1, t3),
        }


def fm_ok(formula, key: bytes, tag: bytes, *args) -> bool:
    """Recompute ``formula(key, *args)`` and compare it to ``tag`` in constant time."""
    return hmac.compare_digest(formula(key, *args), tag)


def session_handle(id_sn: str, mac1_tag: bytes) -> bytes:
    """Identifies one handshake attempt. CH keys its half-open state by this
    handle (not by ID_SN alone) so a forged M1 that claims to come from SN-1
    cannot overwrite SN-1's genuine handshake that is in progress."""
    return H("SID", id_sn, mac1_tag)


# =============================================================== Cluster head
@dataclass
class _PendingCH:
    eph: ECKeyPair
    id_sn: str
    t1: int
    t2: int
    r_sn: bytes
    created: int


@dataclass
class _HalfOpen:
    keys: object
    t4: int
    channel: SecureChannel


class ClusterHead:
    def __init__(self, keypair: ECKeyPair, creds: Credentials, params: SystemParams, clock):
        if creds.role != ROLE_CH:
            raise ValueError("credentials are not for a cluster head")
        self.keypair, self.creds, self.params, self.clock = keypair, creds, params, clock
        self.id = creds.node_id
        self.pending: dict[bytes, _PendingCH] = {}   # session handle -> half-open state
        self.awaiting_m5: dict[str, _HalfOpen] = {}
        self.sessions: dict[str, SecureChannel] = {}
        self.replay = ReplayCache(params.window_ms)
        self.denylist: set[str] = set()
        self.stats = Stats()

    def _expire_pending(self, now: int) -> None:
        horizon = 2 * self.params.window_ms
        for sid in [s for s, p in self.pending.items() if now - p.created > horizon]:
            del self.pending[sid]

    def on_m1(self, m1: dict) -> dict:
        now = self.clock.now_ms()
        id_sn, id_ch, t1, r_sn, tag1 = (fld(m1, "id_sn", str), fld(m1, "id_ch", str), fld(m1, "t1", int),
                                       fld(m1, "r_sn", bytes), fld(m1, "mac1", bytes))
        if id_ch != self.id:
            raise StateError("not-for-me", id_ch)
        if id_sn in self.denylist:
            raise AuthenticationError("revoked", id_sn)
        _require_fresh(t1, now, self.params.window_ms, "T1")
        # CH cannot check mac1 (it does not know RS_SN), but it can refuse an
        # exact copy of an M1 it already forwarded.
        try:
            if not self.replay.check_and_add(H("M1", id_sn, tag1), t1, now):
                raise FreshnessError("replayed-m1", id_sn)
        except OverflowError:
            raise ResourceError("replay-cache-full") from None
        self._expire_pending(now)
        if len(self.pending) >= self.params.max_pending_per_ch:
            raise ResourceError("too-many-pending")
        eph = generate_ephemeral()
        self.stats.ecc_ops += 1
        self.stats.states_allocated += 1
        t2 = now
        self.pending[session_handle(id_sn, tag1)] = _PendingCH(eph, id_sn, t1, t2, r_sn, now)
        r_ch = eph.public_bytes
        return {"type": "M2", "id_ch": self.id, "t2": t2, "r_ch": r_ch, "m1": dict(m1),
                "mac2": fm.mac2(self.creds.rs, self.id, t2, r_ch, id_sn, t1, r_sn, tag1)}

    def on_m3(self, m3: dict) -> dict:
        now = self.clock.now_ms()
        id_sn, t3, a_ch, a_sn = fld(m3, "id_sn", str), fld(m3, "t3", int), fld(m3, "auth_ch", bytes), fld(m3, "auth_sn", bytes)
        sid = fld(m3, "sid", bytes)
        p = self.pending.get(sid)
        if p is None or p.id_sn != id_sn:
            raise StateError("no-pending-session", id_sn)
        _require_fresh(t3, now, self.params.window_ms, "T3")
        r_ch = p.eph.public_bytes
        if not fm_ok(fm.auth_ch, self.creds.rs, a_ch, self.creds.bs_id, self.id, id_sn, p.r_sn, r_ch, p.t2, t3):
            raise AuthenticationError("bad-auth-ch")
        del self.pending[sid]
        shared = p.eph.exchange(p.r_sn)           # Z = r_CH * R_SN
        self.stats.ecc_ops += 1
        keys = derive_session_keys(shared, id_sn, self.id, p.r_sn, r_ch, p.t1, t3)
        del p.eph                                 # forget r_CH: forward secrecy
        t4 = now
        ch = SecureChannel(keys.k_enc, id_sn, self.id, "CH->SN", now,
                           self.params.session_max_messages, self.params.session_lifetime_ms)
        self.awaiting_m5[id_sn] = _HalfOpen(keys, t4, ch)
        return {"type": "M4", "id_ch": self.id, "id_sn": id_sn, "r_ch": r_ch, "t3": t3, "auth_sn": a_sn,
                "t4": t4, "conf_ch": fm.conf_ch(keys.k_conf, self.id, id_sn, t4)}

    def on_m5(self, m5: dict) -> dict:
        id_sn, tag = fld(m5, "id_sn", str), fld(m5, "conf_sn", bytes)
        h = self.awaiting_m5.get(id_sn)
        if h is None:
            raise StateError("no-half-open-session", id_sn)
        if not fm_ok(fm.conf_sn, h.keys.k_conf, tag, id_sn, self.id, h.t4):
            raise AuthenticationError("bad-conf-sn")
        del self.awaiting_m5[id_sn]
        self.sessions[id_sn] = h.channel      # replaces any older session of this SN
        return {"type": "OK", "id_sn": id_sn}

    # ---- data
    def open_data(self, frame: dict) -> bytes:
        id_sn = fld(frame, "id_sn", str)
        ch = self.sessions.get(id_sn)
        if ch is None:
            raise StateError("no-session", id_sn)
        return ch.open(frame)

    def seal_data(self, id_sn: str, plaintext: bytes) -> dict:
        return self.sessions[id_sn].seal(plaintext, self.clock.now_ms())

    # ---- maintenance (see maintenance.py)
    def on_revocation(self, notice: dict) -> None:
        from .maintenance import verify_revocation
        verify_revocation(notice, self.creds.bs_public, self.clock.now_ms(), self.params.window_ms)
        nid = notice["node_id"]
        self.denylist.add(nid)
        self.sessions.pop(nid, None)
        self.awaiting_m5.pop(nid, None)
        for sid in [s for s, p in self.pending.items() if p.id_sn == nid]:
            del self.pending[sid]


# =============================================================== Sensor node
@dataclass
class _PendingSN:
    eph: ECKeyPair
    id_ch: str
    t1: int


class SensorNode:
    def __init__(self, keypair: ECKeyPair, creds: Credentials, params: SystemParams, clock):
        if creds.role != ROLE_SN:
            raise ValueError("credentials are not for a sensor node")
        self.keypair, self.creds, self.params, self.clock = keypair, creds, params, clock
        self.id = creds.node_id
        self.pending: _PendingSN | None = None
        self.channel: SecureChannel | None = None
        self.stats = Stats()

    def start_auth(self, id_ch: str) -> dict:
        eph = generate_ephemeral()
        self.stats.ecc_ops += 1
        t1 = self.clock.now_ms()
        self.pending = _PendingSN(eph, id_ch, t1)
        r_sn = eph.public_bytes
        return {"type": "M1", "id_sn": self.id, "id_ch": id_ch, "t1": t1, "r_sn": r_sn,
                "mac1": fm.mac1(self.creds.rs, self.id, id_ch, t1, r_sn)}

    def on_m4(self, m4: dict) -> dict:
        now = self.clock.now_ms()
        p = self.pending
        if p is None:
            raise StateError("no-pending-request")
        id_ch, r_ch, t3, a_sn, t4, c_ch = (fld(m4, "id_ch", str), fld(m4, "r_ch", bytes), fld(m4, "t3", int),
                                          fld(m4, "auth_sn", bytes), fld(m4, "t4", int), fld(m4, "conf_ch", bytes))
        if id_ch != p.id_ch:
            raise AuthenticationError("unexpected-ch", id_ch)
        _require_fresh(t3, now, self.params.window_ms, "T3")
        _require_fresh(t4, now, self.params.window_ms, "T4")
        r_sn = p.eph.public_bytes
        # BS vouches for CH and R_CH, *for our T1 and R_SN*  -> authenticates CH, rules out old answers
        if not fm_ok(fm.auth_sn, self.creds.rs, a_sn, self.creds.bs_id, self.id, id_ch, r_sn, r_ch, p.t1, t3):
            raise AuthenticationError("bad-auth-sn")
        shared = p.eph.exchange(r_ch)            # Z = r_SN * R_CH (validates R_CH on the curve)
        self.stats.ecc_ops += 1
        keys = derive_session_keys(shared, self.id, id_ch, r_sn, r_ch, p.t1, t3)
        if not fm_ok(fm.conf_ch, keys.k_conf, c_ch, id_ch, self.id, t4):
            raise AuthenticationError("bad-conf-ch")
        self.pending = None                      # forget r_SN: forward secrecy
        self.channel = SecureChannel(keys.k_enc, self.id, id_ch, "SN->CH", now,
                                     self.params.session_max_messages, self.params.session_lifetime_ms)
        return {"type": "M5", "id_sn": self.id, "id_ch": id_ch, "t4": t4,
                "conf_sn": fm.conf_sn(keys.k_conf, self.id, id_ch, t4)}

    def seal_data(self, plaintext: bytes) -> dict:
        if self.channel is None:
            raise StateError("no-session")
        return self.channel.seal(plaintext, self.clock.now_ms())

    def open_data(self, frame: dict) -> bytes:
        if self.channel is None:
            raise StateError("no-session")
        return self.channel.open(frame)


__all__ = ["BaseStation", "ClusterHead", "SensorNode", "fm_ok", "session_handle"]
