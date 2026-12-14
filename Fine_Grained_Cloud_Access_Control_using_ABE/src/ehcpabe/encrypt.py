"""Hierarchical Encrypt (DESIGN.md §3.3).

k files with a hierarchical relationship are encrypted under ONE integrated access tree. The
attribute (leaf) components are computed once and shared by every level. That sharing is
where the time and space saving over "k separate CP-ABE ciphertexts" comes from.
"""
from __future__ import annotations

import os
from typing import Mapping, Union

from .authority import hash_attr
from .errors import PolicyError
from .keys import Ciphertext, LevelCT, OwnerState, PublicKey
from .pairing import PairingGroup, get_group
from .policy import AccessTree, Node, derived_access_risks
from .sss import eval_poly, random_poly
from .symmetric import aead_encrypt, hkdf, new_key

KEK_INFO = b"EHCPABE/v1/kek"


# ---- building blocks, also used by extend.py ---------------------------------------------------
def share_subtree(grp: PairingGroup, node: Node, secret: int, polys: dict[str, list[int]]) -> None:
    """Top-down Shamir sharing: give ``node`` the value ``secret`` and recurse into its children.

    Gate with threshold t: q = random polynomial of degree t-1 with q(0) = secret, and child i
    receives q(i). A leaf just stores its share as a constant "polynomial" [share].
    """
    if node.is_leaf:
        polys[node.id] = [secret % grp.order]
        return
    q = random_poly(secret, node.threshold - 1, grp.order)
    polys[node.id] = q
    for i, child in enumerate(node.children, start=1):
        share_subtree(grp, child, eval_poly(q, i, grp.order), polys)


def leaf_components(grp: PairingGroup, node: Node, share: int):
    """C_y = g1^(q_y(0)) ∈ G1 and C'_y = H(att(y))^(q_y(0)) ∈ G2."""
    return grp.g1_mul(grp.g1(), share), grp.g2_mul(hash_attr(grp, node.attr), share)


def level_kek(grp: PairingGroup, Z, ct_id: bytes, label: str, C) -> bytes:
    """KEK_i = HKDF(Z_i, salt = ct_id, info = "EHCPABE/v1/kek" | label | C_i).

    Binding ct_id, label and C_i means a level header cannot be moved to another ciphertext or
    level without the key changing (and the AES-GCM tag failing).
    """
    info = KEK_INFO + b"|" + label.encode() + b"|" + grp.g1_to_bytes(C)
    return hkdf(grp.gt_to_bytes(Z), salt=ct_id, info=info)


def aad_wrap(ct_id: bytes, label: str) -> bytes:
    return b"EHCPABE/v1/wrap|" + ct_id + b"|" + label.encode()


def aad_body(ct_id: bytes, label: str, name: str) -> bytes:
    return b"EHCPABE/v1/body|" + ct_id + b"|" + label.encode() + b"|" + name.encode()


def level_header(grp: PairingGroup, pk: PublicKey, ct_id: bytes, label: str, s: int, dek: bytes):
    """C_i = h^(s_i);  Z_i = Y^(s_i);  W_i = AES-GCM(KEK_i, DEK_i)."""
    C = grp.g1_mul(pk.h, s)
    Z = grp.gt_pow(pk.Y(grp), s)
    wrapped = aead_encrypt(level_kek(grp, Z, ct_id, label, C), dek, aad_wrap(ct_id, label))
    return C, wrapped


def make_level(grp, pk, ct_id, label, node_id, s, data: bytes, name: str = ""):
    dek = new_key()
    C, wrapped = level_header(grp, pk, ct_id, label, s, dek)
    body = aead_encrypt(dek, data, aad_body(ct_id, label, name))
    return LevelCT(node_id=node_id, C=C, wrapped_dek=wrapped, body=body, name=name), dek


# ---- the algorithm --------------------------------------------------------------------------------
FileSpec = Union[bytes, tuple[str, bytes]]   # data, or (file name, data)


def encrypt(pk: PublicKey, policy: Union[str, AccessTree], files: Mapping[str, FileSpec],
            grp: PairingGroup | None = None,
            allow_derived_access: bool = False) -> tuple[Ciphertext, OwnerState]:
    """Encrypt hierarchical files under one integrated access tree.

    policy  e.g. "@full( @report( @summary(doctor or nurse) and cardiology ) and senior )"
    files   {label: data} or {label: (name, data)}; exactly one entry per @label in the policy.
    Returns (ciphertext for the cloud, OwnerState kept privately by the owner).

    A level that sits under a non-AND gate can be derived by users outside its own policy (see
    ``policy.derived_access_risks``). That is refused with PolicyError unless
    ``allow_derived_access=True``, in which case the wider access is intended and accepted.
    """
    grp = grp or get_group()
    tree = AccessTree.parse(policy) if isinstance(policy, str) else policy.copy()
    tnodes = tree.transport_nodes()
    if not tnodes:
        raise PolicyError("policy has no @level labels; mark at least one transport node")
    missing, extra = set(tnodes) - set(files), set(files) - set(tnodes)
    if missing or extra:
        raise PolicyError(f"files must match levels exactly; missing={sorted(missing)} "
                          f"unexpected={sorted(extra)}")

    risks = derived_access_risks(tree)
    if risks and not allow_derived_access:
        raise PolicyError("; ".join(risks) + ". Make every gate above a level an AND gate, or pass "
                          "allow_derived_access=True if this wider access is intended.")
    ct_id = os.urandom(16)
    polys: dict[str, list[int]] = {}
    share_subtree(grp, tree.root, grp.random_scalar(), polys)   # s = q_root(0) random

    leaves = {n.id: leaf_components(grp, n, polys[n.id][0]) for n in tree.leaves()}

    levels, deks = {}, {}
    for label, node in tnodes.items():
        spec = files[label]
        name, data = (spec if isinstance(spec, tuple) else ("", spec))
        if not isinstance(data, (bytes, bytearray)):
            raise TypeError(f"file for @{label} must be bytes")
        levels[label], deks[label] = make_level(grp, pk, ct_id, label, node.id,
                                                polys[node.id][0], bytes(data), name)
    ct = Ciphertext(ct_id=ct_id, tree=tree, leaves=leaves, levels=levels)
    return ct, OwnerState(ct_id=ct_id, polys=polys, deks=deks)
