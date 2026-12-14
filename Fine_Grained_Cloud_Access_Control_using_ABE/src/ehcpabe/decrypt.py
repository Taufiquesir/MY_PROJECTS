"""Decrypt (DESIGN.md §3.4).

Two passes:

1. **Plan** (symbolic, no crypto): from the public tree and the key's attribute names, work out
   which nodes the key can reach (``policy.make_plan``). If a requested level is unreachable,
   raise ``AccessDenied`` immediately, without wasting pairings.
2. **Evaluate** (crypto): compute F_x = e(g1,g2)^(r·q_x(0)) for exactly the nodes the plan
   needs, memoised, then unblind each level key.
"""
from __future__ import annotations

from typing import Iterable, Optional

from .encrypt import aad_body, aad_wrap, level_kek
from .errors import AccessDenied
from .keys import Ciphertext, SecretKey
from .pairing import PairingGroup, get_group
from .policy import Node, make_plan
from .sss import lagrange_coeffs
from .symmetric import aead_decrypt


class _Evaluator:
    def __init__(self, grp: PairingGroup, sk: SecretKey, ct: Ciphertext):
        self.grp, self.sk, self.ct = grp, sk, ct
        self.plan = make_plan(ct.tree, sk.attrs)
        self.parents = ct.tree.parents()
        self.memo: dict[str, object] = {}
        self.pairings = 0  # for statistics

    def _interpolate(self, points: list[tuple[int, object]], z: int):
        """Π F_i^(L_i(z)): Lagrange interpolation *in the exponent* (values are GT elements)."""
        grp = self.grp
        coeffs = lagrange_coeffs([x for x, _ in points], z, grp.order)
        acc = grp.gt_one()
        for (_, val), c in zip(points, coeffs):
            acc = grp.gt_mul(acc, val if c == 1 else grp.gt_pow(val, c))
        return acc

    def _basis(self, gate: Node) -> list[tuple[int, object]]:
        """t known points of the gate's polynomial (children first, then (0, own value))."""
        pts = [(i, self.value(c)) for i, c in enumerate(gate.children, start=1)
               if self.plan.up[c.id]][:gate.threshold]
        if len(pts) < gate.threshold:
            pts.append((0, self.value(gate)))   # gate's own q(0) learned from its parent
        return pts

    def value(self, n: Node):
        """F_n = e(g1, g2)^(r · q_n(0)), or KeyError if the plan says it is unreachable."""
        if n.id in self.memo:
            return self.memo[n.id]
        grp = self.grp
        if self.plan.up[n.id]:
            if n.is_leaf:
                Dj, Dpj = self.sk.comps[n.attr]
                Cy, Cpy = self.ct.leaves[n.id]
                # e(C_y, D_j) · e(-D'_j, C'_y) = e(g1,g2)^(r q_y(0))   (H(j) terms cancel)
                v = grp.multi_pair([Cy, grp.g1_neg(Dpj)], [Dj, Cpy])
                self.pairings += 2
            else:
                pts = [(i, self.value(c)) for i, c in enumerate(n.children, start=1)
                       if self.plan.up[c.id]][:n.threshold]
                v = self._interpolate(pts, 0)
        elif n.id in self.plan.from_top:
            parent, idx = self.parents[n.id]
            v = self._interpolate(self._basis(parent), idx)
        else:
            raise KeyError(n.id)
        self.memo[n.id] = v
        return v


def decrypt(sk: SecretKey, ct: Ciphertext, levels: Optional[Iterable[str]] = None,
            grp: PairingGroup | None = None) -> dict[str, bytes]:
    """Return {label: plaintext} for the requested levels (default: every reachable level).

    Raises AccessDenied if a requested level (or, by default, every level) is unreachable, and
    IntegrityError if the math does not check out (tampering, collusion, wrong authority).
    """
    grp = grp or get_group()
    ev = _Evaluator(grp, sk, ct)
    tnodes = ct.tree.transport_nodes()
    reachable = [lbl for lbl, n in tnodes.items() if ev.plan.known(n.id)]
    if levels is None:
        wanted = reachable
        if not wanted:
            raise AccessDenied("attributes satisfy no level of this ciphertext")
    else:
        wanted = list(levels)
        unknown = [l for l in wanted if l not in tnodes]
        if unknown:
            raise KeyError(f"no such level(s): {unknown}")
        denied = [l for l in wanted if l not in reachable]
        if denied:
            raise AccessDenied(f"attributes do not satisfy level(s) {denied}")

    out = {}
    for label in wanted:
        lv = ct.levels[label]
        A = ev.value(tnodes[label])                          # e(g1,g2)^(r s_i)
        # e(C_i, D) = e(g1,g2)^(β s_i (α + r)/β) = e(g1,g2)^(s_i (α + r))
        Z = grp.gt_mul(grp.pair(lv.C, sk.D), grp.gt_inv(A))  # = e(g1,g2)^(α s_i)
        dek = aead_decrypt(level_kek(grp, Z, ct.ct_id, label, lv.C), lv.wrapped_dek,
                           aad_wrap(ct.ct_id, label))
        out[label] = aead_decrypt(dek, lv.body, aad_body(ct.ct_id, label, lv.name))
    return out


def can_decrypt(attrs: Iterable[str], ct: Ciphertext) -> set[str]:
    """Levels an attribute set could decrypt. Policy check only, no key needed."""
    from .policy import accessible_levels
    return accessible_levels(ct.tree, set(attrs))
