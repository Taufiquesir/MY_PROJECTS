"""Phase 5 - Session key agreement.

Both SN and CH computed an ephemeral key pair. After mutual authentication:

    SN :  Z = r_SN * R_CH          CH :  Z = r_CH * R_SN      (same point: ECDH)
    (K_enc, K_conf) = HKDF(ikm = Z.x,
                           salt = H(T1, T3),
                           info = "MAKA-SK" || ID_SN || ID_CH || R_SN || R_CH)

* Two keys (key separation): K_enc encrypts data, K_conf only computes the
  confirmation MACs. One key, one job.
* info binds the key to both identities and both points, so a key computed in
  one context can never be valid in another.
* r_SN and r_CH are deleted right after: a later capture of the long-term
  secrets (RS_i, d_i, even x_BS) cannot recompute Z -> forward secrecy.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..common.crypto import H, KDF
from ..common.encoding import encode


@dataclass(frozen=True)
class SessionKeys:
    k_enc: bytes
    k_conf: bytes


def derive_session_keys(shared_x: bytes, id_sn: str, id_ch: str, r_sn: bytes, r_ch: bytes, t1: int, t3: int) -> SessionKeys:
    okm = KDF(shared_x, salt=H(t1, t3), info=encode("MAKA-SK", id_sn, id_ch, r_sn, r_ch), length=64)
    return SessionKeys(k_enc=okm[:32], k_conf=okm[32:])
