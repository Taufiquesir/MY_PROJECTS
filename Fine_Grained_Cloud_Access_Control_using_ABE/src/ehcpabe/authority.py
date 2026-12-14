"""Attribute Authority: Setup and KeyGen (DESIGN.md §3.1–3.2)."""
from __future__ import annotations

import secrets
from functools import lru_cache
from typing import Iterable

from .errors import PolicyError
from .keys import MasterKey, PublicKey, SecretKey
from .pairing import PairingGroup, get_group
from .policy import normalize_attr


@lru_cache(maxsize=4096)
def _hash_attr_cached(backend: str, attr: str):
    return get_group(backend).hash_to_g2(b"attr:" + attr.encode())


def hash_attr(grp: PairingGroup, attr: str):
    """H(attr) ∈ G2: the random oracle that maps an attribute *name* to a curve point.

    Any string can become an attribute without the authority publishing anything per attribute
    (a "large universe"). The ``attr:`` prefix separates this use from any other hash input.
    """
    return _hash_attr_cached(grp.name, normalize_attr(attr))


def setup(grp: PairingGroup | None = None) -> tuple[PublicKey, MasterKey]:
    """α, β ← Zr*;  PK = (h = g1^β, g1^α);  MSK = (α, β)."""
    grp = grp or get_group()
    alpha = grp.random_scalar()
    beta = grp.random_scalar()  # nonzero, so 1/β exists
    pk = PublicKey(h=grp.g1_mul(grp.g1(), beta), g1_alpha=grp.g1_mul(grp.g1(), alpha))
    return pk, MasterKey(alpha=alpha, beta=beta)


def keygen(pk: PublicKey, msk: MasterKey, attributes: Iterable[str],
           grp: PairingGroup | None = None) -> SecretKey:
    """Issue a key for an attribute set S.

    r ← Zr                         (fresh per USER: this is what stops collusion)
    D    = g2^((α + r)/β)
    D_j  = g2^r · H(j)^(r_j)       for each j ∈ S  (r_j fresh per attribute)
    D'_j = g1^(r_j)
    """
    grp = grp or get_group()
    attrs = sorted({normalize_attr(a) for a in attributes})
    if len(attrs) > 4096:
        raise PolicyError("too many attributes for one key")
    r_order = grp.order
    r = grp.random_scalar()
    D = grp.g2_mul(grp.g2(), (msk.alpha + r) * grp.inv(msk.beta) % r_order)
    g2_r = grp.g2_mul(grp.g2(), r)
    comps = {}
    for j in attrs:
        rj = grp.random_scalar()
        Dj = grp.g2_add(g2_r, grp.g2_mul(hash_attr(grp, j), rj))
        Dpj = grp.g1_mul(grp.g1(), rj)
        comps[j] = (Dj, Dpj)
    return SecretKey(key_id=secrets.token_hex(8), D=D, comps=comps)
