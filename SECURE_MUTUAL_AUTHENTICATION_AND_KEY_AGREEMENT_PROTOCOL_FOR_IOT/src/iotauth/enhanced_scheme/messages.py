"""Every formula of the handshake, in ONE place.

If you obtain the exact formulas of Harbi et al. (2019), this is the file to
edit. Each function returns the MAC tag; the verifier recomputes the same
function and compares in constant time.

Notation: RS_x registration secret, R_x = r_x*G ephemeral point, T_x timestamp,
          SK_conf the key-confirmation key derived in session_key.py
"""
from __future__ import annotations

from ..common.crypto import MAC


def mac1(rs_sn, id_sn, id_ch, t1, r_sn):
    """M1: SN proves knowledge of RS_SN, bound to a fresh T1 and fresh R_SN."""
    return MAC(rs_sn, "M1", id_sn, id_ch, t1, r_sn)


def mac2(rs_ch, id_ch, t2, r_ch, id_sn, t1, r_sn, m1_tag):
    """M2: CH proves knowledge of RS_CH and binds its R_CH to the SN request."""
    return MAC(rs_ch, "M2", id_ch, t2, r_ch, id_sn, t1, r_sn, m1_tag)


def auth_ch(rs_ch, bs_id, id_ch, id_sn, r_sn, r_ch, t2, t3):
    """M3 part for CH: "BS vouches that SN is genuine and R_SN is its point"."""
    return MAC(rs_ch, "M3-CH", bs_id, id_ch, id_sn, r_sn, r_ch, t2, t3)


def auth_sn(rs_sn, bs_id, id_sn, id_ch, r_sn, r_ch, t1, t3):
    """M3 part for SN: "BS vouches that CH is genuine and R_CH is its point".
    Contains SN's own T1 and R_SN, so SN knows it answers *this* request."""
    return MAC(rs_sn, "M3-SN", bs_id, id_sn, id_ch, r_sn, r_ch, t1, t3)


def conf_ch(k_conf, id_ch, id_sn, t4):
    """M4 key confirmation: CH proves it derived the same session key."""
    return MAC(k_conf, "M4-CONF", id_ch, id_sn, t4)


def conf_sn(k_conf, id_sn, id_ch, t4):
    """M5 key confirmation: SN proves it derived the same session key."""
    return MAC(k_conf, "M5-CONF", id_sn, id_ch, t4)
