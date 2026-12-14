"""Extendable policy: external and internal extension (DESIGN.md §3.5).

Every function returns NEW objects ``(ct2, state2, report)`` and never mutates its inputs, so
callers can ``diff_ciphertexts(ct, ct2)`` to show exactly what changed in the cloud copy.

| function                         | old cloud components changed?                         |
|----------------------------------|-------------------------------------------------------|
| extend_external                  | none                                                  |
| extend_internal_attach           | none                                                  |
| extend_internal_graft(tighten=F) | none                                                  |
| extend_internal_graft(tighten=T) | only leaves/levels inside the grafted gate's subtree  |
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .encrypt import leaf_components, level_header, make_level, share_subtree
from .errors import ExtensionError, PolicyError
from .keys import Ciphertext, OwnerState, PublicKey
from .pairing import PairingGroup, get_group
from .policy import AccessTree, Node, _Parser, derived_access_risks
from .sss import eval_poly, poly_with_constraints


@dataclass
class ExtensionReport:
    operation: str
    new_levels: list[str] = field(default_factory=list)
    added_leaves: int = 0
    refreshed_leaves: int = 0        # leaves whose components were recomputed (minor update)
    rewrapped_levels: list[str] = field(default_factory=list)
    note: str = ""


def _check(ct: Ciphertext, state: OwnerState) -> None:
    if ct.ct_id != state.ct_id:
        raise ExtensionError("owner state belongs to a different ciphertext")


def _parse_subtree(tree: AccessTree, text: str) -> Node:
    """Parse ``text`` into nodes that take ids from ``tree``'s counter (so ids stay unique)."""
    node = _Parser(text, tree).parse()
    if any(n.label for n in _iter(node)):
        raise ExtensionError("the added sub-policy must not contain @labels; pass `label=` instead")
    return node


def _iter(node: Node):
    stack = [node]
    while stack:
        n = stack.pop()
        yield n
        stack.extend(n.children)


def _check_risks(ct2: Ciphertext, allow: bool) -> None:
    risks = derived_access_risks(ct2.tree)
    if risks and not allow:
        raise ExtensionError("; ".join(risks) + ". Pass allow_derived_access=True if this wider "
                             "access is intended.")


def _new_label_ok(ct: Ciphertext, label: str) -> str:
    label = label.strip().lower()
    if label in ct.levels:
        raise ExtensionError(f"level @{label} already exists")
    return label


def _add_leaves(grp, ct2: Ciphertext, node: Node, polys) -> int:
    added = 0
    for n in _iter(node):
        if n.is_leaf:
            ct2.leaves[n.id] = leaf_components(grp, n, polys[n.id][0])
            added += 1
    return added


# ------------------------------------------------------------------------------------------------
def extend_external(pk: PublicKey, ct: Ciphertext, state: OwnerState, extra_policy: str,
                    label: str, data: bytes, name: str = "", grp: Optional[PairingGroup] = None,
                    _allow_insecure_or: bool = False):
    """EXTERNAL extension: put a new, *more restricted* level ABOVE the whole existing tree.

    new_root = AND(old_root, extra_policy)        labelled @label, encrypting ``data``

    A polynomial of degree 1 is chosen with q(1) = s_old (the old root's secret, from the owner
    state) and a random q(0) = s_new. ``extra_policy`` is shared from q(2). No old component
    changes.

    Why AND only: under an OR root, q is constant, so s_new = s_old, and anyone satisfying just
    ``extra_policy`` would recover the OLD top level. ``_allow_insecure_or`` exists only so the
    test-suite can demonstrate that leak.
    """
    grp = grp or get_group()
    _check(ct, state)
    label = _new_label_ok(ct, label)
    ct2, st2 = ct.copy(), state.copy()
    tree = ct2.tree
    old_root = tree.root
    extra = _parse_subtree(tree, extra_policy)
    threshold = 1 if _allow_insecure_or else 2
    new_root = tree.make_gate(threshold, [old_root, extra], label=label)
    tree.root = new_root
    tree.validate()

    s_old = st2.polys[old_root.id][0]
    if threshold == 2:
        q = poly_with_constraints({1: s_old}, degree=1, r=grp.order)   # q(0) random
    else:
        q = [s_old]
    st2.polys[new_root.id] = q
    share_subtree(grp, extra, eval_poly(q, 2, grp.order), st2.polys)
    added = _add_leaves(grp, ct2, extra, st2.polys)
    ct2.levels[label], st2.deks[label] = make_level(grp, pk, ct2.ct_id, label, new_root.id,
                                                    q[0], data, name)
    return ct2, st2, ExtensionReport("external", [label], added_leaves=added,
                                     note="old components untouched")


def extend_internal_attach(pk: PublicKey, ct: Ciphertext, state: OwnerState, node_id: str,
                           label: str, data: bytes, name: str = "",
                           grp: Optional[PairingGroup] = None, allow_derived_access: bool = False):
    """INTERNAL extension (no update): make an EXISTING node a new level.

    Example: the tree already contains "(doctor or nurse) and cardiology" as an internal node, and
    the owner now wants a new file readable by exactly that group. Only C_x, W_x and B_x are
    appended.
    """
    grp = grp or get_group()
    _check(ct, state)
    label = _new_label_ok(ct, label)
    ct2, st2 = ct.copy(), state.copy()
    try:
        node = ct2.tree.node(node_id)
    except KeyError:
        raise ExtensionError(f"no node {node_id!r} in this ciphertext") from None
    if node.label:
        raise ExtensionError(f"node {node_id} is already level @{node.label}")
    node.label = label
    ct2.tree.validate()
    _check_risks(ct2, allow_derived_access)
    ct2.levels[label], st2.deks[label] = make_level(grp, pk, ct2.ct_id, label, node.id,
                                                    st2.polys[node.id][0], data, name)
    return ct2, st2, ExtensionReport("internal-attach", [label], note="old components untouched")


def extend_internal_graft(pk: PublicKey, ct: Ciphertext, state: OwnerState, parent_id: str,
                          sub_policy: str, label: Optional[str] = None,
                          data: Optional[bytes] = None, name: str = "", tighten: bool = False,
                          grp: Optional[PairingGroup] = None, allow_derived_access: bool = False):
    """INTERNAL extension: add a new branch ``sub_policy`` under existing gate ``parent_id``.

    tighten=False ("no update"): the gate goes from t-of-n to t-of-(n+1) with the SAME polynomial.
        The new child's share is q(n+1). Nothing old changes, but the gate (and every level
        above it) becomes EASIER to satisfy, because the new branch is one more way in.

    tighten=True ("minor update"): the gate goes from t-of-n to (t+1)-of-(n+1). The gate is
        re-shared with the same q(0), so nothing ABOVE the gate changes. Everything BELOW it is
        re-randomised: leaf components are refreshed and levels inside the subtree get a new C_i
        and a re-wrapped DEK. File bodies are never re-encrypted.

    Optionally the new branch carries a new level (label + data).
    """
    grp = grp or get_group()
    _check(ct, state)
    if (label is None) != (data is None):
        raise ExtensionError("give both label and data for a new level, or neither")
    if label is not None:
        label = _new_label_ok(ct, label)
    ct2, st2 = ct.copy(), state.copy()
    tree = ct2.tree
    try:
        parent = tree.node(parent_id)
    except KeyError:
        raise ExtensionError(f"no node {parent_id!r} in this ciphertext") from None
    if parent.is_leaf:
        raise ExtensionError("cannot graft under a leaf; graft under its parent gate instead")

    branch = _parse_subtree(tree, sub_policy)
    if label:
        branch.label = label
    parent.children.append(branch)
    n_new = len(parent.children)
    if not tighten:                       # tightening yields an AND-like gate; check after it
        _check_risks(ct2, allow_derived_access)
    report = ExtensionReport("internal-graft-tighten" if tighten else "internal-graft")
    old_q = st2.polys[parent.id]

    if not tighten:
        try:
            tree.validate()
        except PolicyError as e:
            raise ExtensionError(str(e)) from None
        share_subtree(grp, branch, eval_poly(old_q, n_new, grp.order), st2.polys)
        report.added_leaves = _add_leaves(grp, ct2, branch, st2.polys)
        report.note = f"gate {parent.id} is now {parent.threshold}-of-{n_new}: access BROADENED"
    else:
        parent.threshold += 1
        tree.validate()
        _check_risks(ct2, allow_derived_access)
        before_leaves = {n.id for n in _iter(parent) if n.is_leaf} - {n.id for n in _iter(branch)}
        # same secret q(0), fresh polynomial of the higher degree
        share_subtree(grp, parent, old_q[0], st2.polys)
        for n in _iter(parent):
            if n.is_leaf:
                ct2.leaves[n.id] = leaf_components(grp, n, st2.polys[n.id][0])
        report.refreshed_leaves = len(before_leaves)
        report.added_leaves = sum(1 for n in _iter(branch) if n.is_leaf)
        # levels strictly inside the subtree got new secrets: new C_i, re-wrapped DEK
        for n in _iter(parent):
            if n.label and n.label in ct2.levels and n is not parent:
                lv = ct2.levels[n.label]
                lv.C, lv.wrapped_dek = level_header(grp, pk, ct2.ct_id, n.label,
                                                    st2.polys[n.id][0], st2.deks[n.label])
                report.rewrapped_levels.append(n.label)
        report.note = (f"gate {parent.id} is now {parent.threshold}-of-{n_new}: access TIGHTENED; "
                       "users holding an older copy of the ciphertext keep their old access")

    if label:
        ct2.levels[label], st2.deks[label] = make_level(grp, pk, ct2.ct_id, label, branch.id,
                                                        st2.polys[branch.id][0], data, name)
        report.new_levels.append(label)
    return ct2, st2, report


# ------------------------------------------------------------------------------------------------
def diff_ciphertexts(old: Ciphertext, new: Ciphertext) -> dict[str, list[str]]:
    """Compare two versions component by component (byte-exact).

    Returns lists of component names that are unchanged, changed, added or removed. Component
    names look like ``leaf:n3``, ``level:report:header`` or ``level:report:body``.
    """
    grp = get_group()

    def comps(ct: Ciphertext) -> dict[str, bytes]:
        d = {f"leaf:{nid}": grp.g1_to_bytes(a) + grp.g2_to_bytes(b)
             for nid, (a, b) in ct.leaves.items()}
        for lbl, lv in ct.levels.items():
            d[f"level:{lbl}:header"] = grp.g1_to_bytes(lv.C) + lv.wrapped_dek
            d[f"level:{lbl}:body"] = lv.body
        return d

    a, b = comps(old), comps(new)
    return {"unchanged": sorted(k for k in a if k in b and a[k] == b[k]),
            "changed": sorted(k for k in a if k in b and a[k] != b[k]),
            "added": sorted(k for k in b if k not in a),
            "removed": sorted(k for k in a if k not in b)}
