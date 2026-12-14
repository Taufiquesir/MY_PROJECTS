"""Device revocation and key update.

Revocation (a node is lost, captured or retired)
    BS : mark record revoked; notice = {ID, T, sig = ECDSA_{x_BS}("REVOKE" | ID | T)}
    BS -> every CH : notice
    CH : verify sig with P_BS and T fresh; add ID to deny list; drop its session
    From now on the BS also refuses that ID in M2 (both as SN and as CH).

Key update (periodic rotation, or after a suspected leak of RS_i)
    node : new key pair (d', Q'), T
    node -> BS : ID, epoch, Q', T, sig = ECDSA_{d_old}(...), tag = MAC(RS_old, ...)
    BS   : T fresh, record active, epoch matches, sig valid under the OLD Q, tag valid
           epoch += 1, Q := Q', RS_new = H(... Q', epoch)
    BS -> node : epoch, wrapped = AEAD_{KDF(RS_old)}(RS_new)
    The attacker needs BOTH d_old and RS_old to hijack an identity.
"""
from __future__ import annotations

from ..common.clock import is_fresh
from ..common.crypto import KDF, MAC, ECKeyPair, H, aead_decrypt, aead_encrypt, mac_ok, verify_signature
from ..common.encoding import encode
from ..common.errors import AuthenticationError, FreshnessError
from ..common.wire import field as fld
from .key_generation import generate_node_keypair
from .registration import Credentials


# ------------------------------------------------------------------ revocation
def revoke(bs, node_id: str) -> dict:
    rec = bs.registry.get(node_id)
    if rec is None:
        raise KeyError(node_id)
    rec.revoked = True
    t = bs.clock.now_ms()
    return {"type": "REVOKE", "node_id": node_id, "t": t, "sig": bs.master.sign("REVOKE", node_id, t)}


def verify_revocation(notice: dict, bs_public: bytes, now: int, window: int) -> None:
    nid, t, sig = fld(notice, "node_id", str), fld(notice, "t", int), fld(notice, "sig", bytes)
    if not is_fresh(t, now, window):
        raise FreshnessError("stale-timestamp", "revocation notice")
    if not verify_signature(bs_public, sig, "REVOKE", nid, t):
        raise AuthenticationError("bad-signature", "revocation notice not signed by BS")


# ------------------------------------------------------------------ key update
def _wrap_key(rs_old: bytes, t: int) -> bytes:
    return KDF(rs_old, salt=H("KU", t), info=b"MAKA-KEY-UPDATE")


def build_key_update(node) -> tuple[dict, ECKeyPair]:
    """Node side. Returns (request, new_keypair). Keep new_keypair until the answer."""
    new = generate_node_keypair()
    c: Credentials = node.creds
    t = node.clock.now_ms()
    body = ("KU", c.node_id, c.epoch, new.public_bytes, t)
    return ({"type": "KU", "node_id": c.node_id, "epoch": c.epoch, "new_q": new.public_bytes, "t": t,
             "sig": node.keypair.sign(*body), "tag": MAC(c.rs, *body)}, new)


def handle_key_update(bs, req: dict) -> dict:
    nid, epoch, new_q, t = fld(req, "node_id", str), fld(req, "epoch", int), fld(req, "new_q", bytes), fld(req, "t", int)
    now = bs.clock.now_ms()
    if not is_fresh(t, now, bs.params.window_ms):
        raise FreshnessError("stale-timestamp", "key update")
    rec = bs.registry.get(nid)
    if rec is None or rec.revoked:
        raise AuthenticationError("unknown-or-revoked", nid)
    if epoch != rec.epoch:
        raise FreshnessError("wrong-epoch", f"{epoch} != {rec.epoch}")   # replay of an old update
    rs_old = bs.rs_of(rec)
    body = ("KU", nid, epoch, new_q, t)
    if not mac_ok(rs_old, fld(req, "tag", bytes), *body):
        raise AuthenticationError("bad-mac", "key update")
    if not verify_signature(rec.q, fld(req, "sig", bytes), *body):
        raise AuthenticationError("bad-signature", "key update not signed with the current private key")
    rec.q, rec.epoch = new_q, rec.epoch + 1
    rs_new = bs.rs_of(rec)
    return {"type": "KU-OK", "node_id": nid, "epoch": rec.epoch,
            "wrapped": aead_encrypt(_wrap_key(rs_old, t), rs_new, encode(nid, rec.epoch))}


def finish_key_update(node, request: dict, answer: dict, new_keypair: ECKeyPair) -> None:
    c: Credentials = node.creds
    epoch = fld(answer, "epoch", int)
    if epoch != c.epoch + 1:
        raise FreshnessError("wrong-epoch")
    rs_new = aead_decrypt(_wrap_key(c.rs, request["t"]), fld(answer, "wrapped", bytes), encode(c.node_id, epoch))
    node.creds = Credentials(c.node_id, c.role, rs_new, epoch, c.bs_id, c.bs_public)
    node.keypair = new_keypair
