"""Baseline: plain BSW07 CP-ABE (Bethencourt–Sahai–Waters, IEEE S&P 2007, §4.2).

Used to show what hierarchical encryption saves. To share k hierarchical files, the baseline
encrypts EACH file separately under its own full policy, so leaf components that the policies
have in common are recomputed and stored k times.

It deliberately reuses the same pairing backend, hash-to-curve, key format (keys come from
``ehcpabe.authority.keygen``, which is exactly BSW07 KeyGen) and AES-GCM layer as EH-CP-ABE.
The only difference in the measurements is therefore the scheme itself.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping, Optional

from ehcpabe.encrypt import aad_body, aad_wrap, leaf_components, level_kek, share_subtree
from ehcpabe.errors import AccessDenied
from ehcpabe.keys import PublicKey, SecretKey
from ehcpabe.pairing import PairingGroup, get_group
from ehcpabe.policy import AccessTree, Node, satisfies
from ehcpabe.sss import lagrange_coeffs
from ehcpabe.symmetric import aead_decrypt, aead_encrypt, new_key

LABEL = "file"


@dataclass
class BSWCiphertext:
    ct_id: bytes
    tree: AccessTree
    leaves: dict[str, tuple[object, object]]
    C: object            # h^s
    wrapped_dek: bytes
    body: bytes

    def size_breakdown(self) -> dict[str, int]:
        g = get_group()
        leaf = len(self.leaves) * (g.G1_BYTES + g.G2_BYTES)
        hdr = g.G1_BYTES + len(self.wrapped_dek)
        return {"leaf_components": leaf, "level_headers": hdr, "bodies": len(self.body),
                "abe_overhead": leaf + hdr, "total": leaf + hdr + len(self.body)}


def encrypt(pk: PublicKey, policy: str, data: bytes,
            grp: Optional[PairingGroup] = None) -> BSWCiphertext:
    """Encrypt: s ← Zr, share s down the tree, C = h^s, key = KDF(Y^s), C_y, C'_y per leaf."""
    grp = grp or get_group()
    tree = AccessTree.parse(policy)
    for n in tree.nodes():
        n.label = None            # labels mean nothing to plain CP-ABE
    ct_id = os.urandom(16)
    polys: dict[str, list[int]] = {}
    s = grp.random_scalar()
    share_subtree(grp, tree.root, s, polys)
    leaves = {n.id: leaf_components(grp, n, polys[n.id][0]) for n in tree.leaves()}
    C = grp.g1_mul(pk.h, s)
    Z = grp.gt_pow(pk.Y(grp), s)
    dek = new_key()
    wrapped = aead_encrypt(level_kek(grp, Z, ct_id, LABEL, C), dek, aad_wrap(ct_id, LABEL))
    body = aead_encrypt(dek, data, aad_body(ct_id, LABEL, ""))
    return BSWCiphertext(ct_id, tree, leaves, C, wrapped, body)


def _decrypt_node(grp, sk: SecretKey, ct: BSWCiphertext, x: Node):
    """BSW07 DecryptNode: returns e(g1,g2)^(r q_x(0)) or None (⊥)."""
    if x.is_leaf:
        if x.attr not in sk.comps:
            return None
        Dj, Dpj = sk.comps[x.attr]
        Cy, Cpy = ct.leaves[x.id]
        return grp.multi_pair([Cy, grp.g1_neg(Dpj)], [Dj, Cpy])
    pts = []
    for i, c in enumerate(x.children, start=1):
        if not satisfies(ct.tree, sk.attrs, c):     # skip unsatisfied subtrees (no pairings)
            continue
        pts.append((i, _decrypt_node(grp, sk, ct, c)))
        if len(pts) == x.threshold:
            break
    if len(pts) < x.threshold:
        return None
    coeffs = lagrange_coeffs([i for i, _ in pts], 0, grp.order)
    acc = grp.gt_one()
    for (_, v), c in zip(pts, coeffs):
        acc = grp.gt_mul(acc, v if c == 1 else grp.gt_pow(v, c))
    return acc


def decrypt(sk: SecretKey, ct: BSWCiphertext, grp: Optional[PairingGroup] = None) -> bytes:
    grp = grp or get_group()
    if not satisfies(ct.tree, sk.attrs):
        raise AccessDenied("attributes do not satisfy the policy")
    A = _decrypt_node(grp, sk, ct, ct.tree.root)
    Z = grp.gt_mul(grp.pair(ct.C, sk.D), grp.gt_inv(A))
    dek = aead_decrypt(level_kek(grp, Z, ct.ct_id, LABEL, ct.C), ct.wrapped_dek,
                       aad_wrap(ct.ct_id, LABEL))
    return aead_decrypt(dek, ct.body, aad_body(ct.ct_id, LABEL, ""))


# ---- helpers to run the baseline on a hierarchical workload ------------------------------------
def level_policies(hier_policy: str) -> dict[str, str]:
    """Split an integrated policy into one stand-alone policy per level.

    For each @label, the subtree under that label is printed without labels.
    """
    tree = AccessTree.parse(hier_policy)
    return {lbl: tree.to_string(node, labels=False) for lbl, node in tree.transport_nodes().items()}


def encrypt_files(pk: PublicKey, hier_policy: str, files: Mapping[str, bytes],
                  grp: Optional[PairingGroup] = None) -> dict[str, BSWCiphertext]:
    """Baseline for k hierarchical files: k independent BSW07 ciphertexts."""
    pols = level_policies(hier_policy)
    return {lbl: encrypt(pk, pols[lbl], files[lbl], grp) for lbl in pols}


def decrypt_files(sk: SecretKey, cts: Mapping[str, BSWCiphertext],
                  grp: Optional[PairingGroup] = None) -> dict[str, bytes]:
    out = {}
    for lbl, ct in cts.items():
        if satisfies(ct.tree, sk.attrs):
            out[lbl] = decrypt(sk, ct, grp)
    return out
