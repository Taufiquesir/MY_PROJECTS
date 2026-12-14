"""Access-policy language, access tree, and the symbolic "who can decrypt what" planner.

Grammar (``and`` binds tighter than ``or``; keywords are case-insensitive)::

    expr     := and_expr ( "or" and_expr )*
    and_expr := atom ( "and" atom )*
    atom     := "(" expr ")"
              | INT "of" "(" expr ( "," expr )* ")"      threshold gate: t of n
              | "@" LABEL "(" expr ")"                    transport node (a hierarchy level)
              | ATTRIBUTE

Examples::

    doctor and cardiology
    (doctor or nurse) and 2 of (senior, board_certified, on_call)
    @full( @report( @summary(doctor or nurse) and cardiology ) and senior )

Attributes are normalised to lower case, so ``Doctor`` and ``doctor`` are the same attribute.
Allowed characters: letters, digits, and ``_ : . - =`` (so ``dept:cardiology`` or
``clearance=3`` work). ``and``, ``or`` and ``of`` are reserved words.

Each node has a stable, unique ``id`` (``n0``, ``n1``, ...). Ids never change, even when the tree
is extended, which is how we prove old ciphertext components stayed untouched.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterator, Optional

from .errors import PolicyError

MAX_NODES = 4096          # refuse absurd trees (denial-of-service guard)
ATTR_RE = re.compile(r"[a-z0-9_][a-z0-9_:.\-=]*")
LABEL_RE = re.compile(r"[a-z0-9_][a-z0-9_\-]*")
KEYWORDS = {"and", "or", "of"}


def normalize_attr(a: str) -> str:
    a = a.strip().lower()
    if not ATTR_RE.fullmatch(a) or a in KEYWORDS:
        raise PolicyError(f"invalid attribute name {a!r}")
    return a


# ----------------------------------------------------------------------------------------------
# Tree data structure
# ----------------------------------------------------------------------------------------------
@dataclass
class Node:
    id: str
    threshold: int = 0                     # 0 for leaves
    children: list["Node"] = field(default_factory=list)
    attr: Optional[str] = None            # set only for leaves
    label: Optional[str] = None           # set only for transport nodes

    @property
    def is_leaf(self) -> bool:
        return self.attr is not None

    def describe(self) -> str:
        if self.is_leaf:
            core = self.attr
        else:
            n, t = len(self.children), self.threshold
            kind = "AND" if t == n else "OR" if t == 1 else f"{t}-of-{n}"
            core = f"{kind}({t}/{n})"
        return f"@{self.label} {core}" if self.label else core


@dataclass
class AccessTree:
    root: Node
    next_id: int = 0

    # ---- construction ----------------------------------------------------------------------
    @classmethod
    def parse(cls, text: str) -> "AccessTree":
        tree = cls(root=None)  # type: ignore[arg-type]
        tree.root = _Parser(text, tree).parse()
        tree.validate()
        return tree

    def new_id(self) -> str:
        nid = f"n{self.next_id}"
        self.next_id += 1
        return nid

    def make_leaf(self, attr: str, label: Optional[str] = None) -> Node:
        return Node(id=self.new_id(), attr=normalize_attr(attr), label=label)

    def make_gate(self, threshold: int, children: list[Node], label: Optional[str] = None) -> Node:
        return Node(id=self.new_id(), threshold=threshold, children=children, label=label)

    # ---- navigation ------------------------------------------------------------------------
    def nodes(self) -> Iterator[Node]:
        stack = [self.root]
        while stack:
            n = stack.pop()
            yield n
            stack.extend(reversed(n.children))

    def node(self, node_id: str) -> Node:
        for n in self.nodes():
            if n.id == node_id:
                return n
        raise KeyError(f"no node with id {node_id!r}")

    def parents(self) -> dict[str, tuple[Node, int]]:
        """node_id -> (parent node, 1-based index of the node among the parent's children)."""
        out: dict[str, tuple[Node, int]] = {}
        for n in self.nodes():
            for i, c in enumerate(n.children, start=1):
                out[c.id] = (n, i)
        return out

    def leaves(self) -> list[Node]:
        return [n for n in self.nodes() if n.is_leaf]

    def transport_nodes(self) -> dict[str, Node]:
        return {n.label: n for n in self.nodes() if n.label}

    def subtree_ids(self, node: Node) -> set[str]:
        out, stack = set(), [node]
        while stack:
            n = stack.pop()
            out.add(n.id)
            stack.extend(n.children)
        return out

    # ---- checks ----------------------------------------------------------------------------
    def validate(self) -> None:
        seen_ids, seen_labels, count = set(), set(), 0
        for n in self.nodes():
            count += 1
            if count > MAX_NODES:
                raise PolicyError(f"policy too large (> {MAX_NODES} nodes)")
            if n.id in seen_ids:
                raise PolicyError(f"duplicate node id {n.id}")
            seen_ids.add(n.id)
            if n.label is not None:
                if not LABEL_RE.fullmatch(n.label):
                    raise PolicyError(f"invalid level label {n.label!r}")
                if n.label in seen_labels:
                    raise PolicyError(f"duplicate level label @{n.label}")
                seen_labels.add(n.label)
            if n.is_leaf:
                if n.children:
                    raise PolicyError("leaf with children")
            else:
                if not n.children:
                    raise PolicyError("gate without children")
                if not 1 <= n.threshold <= len(n.children):
                    raise PolicyError(
                        f"threshold {n.threshold} invalid for {len(n.children)} children "
                        "(need 1 <= t <= n)")

    # ---- printing --------------------------------------------------------------------------
    def to_string(self, node: Optional[Node] = None, labels: bool = True) -> str:
        n = node or self.root
        if n.is_leaf:
            s = n.attr
        else:
            parts = [self._child_str(c, labels) for c in n.children]
            if n.threshold == len(n.children) and len(parts) > 1:
                s = " and ".join(parts)
            elif n.threshold == 1 and len(parts) > 1:
                s = " or ".join(parts)
            else:
                s = f"{n.threshold} of ({', '.join(self.to_string(c, labels) for c in n.children)})"
        if labels and n.label:
            return f"@{n.label}({s})"
        return s

    def _child_str(self, c: Node, labels: bool) -> str:
        # Parenthesise an unlabelled gate child so that "a and (b or c)" keeps its meaning.
        s = self.to_string(c, labels)
        if not c.is_leaf and not (labels and c.label) and len(c.children) > 1:
            return f"({s})"
        return s

    def pretty(self) -> str:
        """ASCII drawing of the tree (used by the demo)."""
        lines: list[str] = []

        def rec(n: Node, prefix: str, last: bool, is_root: bool):
            conn = "" if is_root else ("└── " if last else "├── ")
            lines.append(f"{prefix}{conn}{n.describe()}  [{n.id}]")
            ext = "" if is_root else ("    " if last else "│   ")
            for i, c in enumerate(n.children):
                rec(c, prefix + ext, i == len(n.children) - 1, False)

        rec(self.root, "", True, True)
        return "\n".join(lines)

    # ---- (de)serialisation -----------------------------------------------------------------
    def to_dict(self) -> dict:
        def enc(n: Node) -> dict:
            d: dict = {"id": n.id}
            if n.label:
                d["label"] = n.label
            if n.is_leaf:
                d["attr"] = n.attr
            else:
                d["t"] = n.threshold
                d["children"] = [enc(c) for c in n.children]
            return d
        return {"next_id": self.next_id, "root": enc(self.root)}

    @classmethod
    def from_dict(cls, d: dict) -> "AccessTree":
        def dec(x: dict) -> Node:
            if "attr" in x:
                return Node(id=x["id"], attr=normalize_attr(x["attr"]), label=x.get("label"))
            return Node(id=x["id"], threshold=int(x["t"]),
                        children=[dec(c) for c in x["children"]], label=x.get("label"))
        tree = cls(root=dec(d["root"]), next_id=int(d["next_id"]))
        tree.validate()
        return tree

    def copy(self) -> "AccessTree":
        return AccessTree.from_dict(self.to_dict())


# ----------------------------------------------------------------------------------------------
# Parser (recursive descent)
# ----------------------------------------------------------------------------------------------
_TOKEN_RE = re.compile(r"\s*(?:(\()|(\))|(,)|(@[A-Za-z0-9_\-]+)|([A-Za-z0-9_:.\-=]+))")


class _Parser:
    def __init__(self, text: str, tree: AccessTree):
        if not isinstance(text, str) or not text.strip():
            raise PolicyError("empty policy")
        self.tree = tree
        self.toks = self._tokenize(text)
        self.pos = 0

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        toks, pos = [], 0
        text = text.rstrip()
        while pos < len(text):
            m = _TOKEN_RE.match(text, pos)
            if not m or m.end() == pos:
                raise PolicyError(f"unexpected character {text[pos:].strip()[:1]!r} at {pos}")
            toks.append(next(g for g in m.groups() if g is not None))
            pos = m.end()
        return toks

    def peek(self) -> Optional[str]:
        return self.toks[self.pos] if self.pos < len(self.toks) else None

    def take(self, expected: Optional[str] = None) -> str:
        tok = self.peek()
        if tok is None:
            raise PolicyError(f"unexpected end of policy (expected {expected or 'more'})")
        if expected is not None and tok.lower() != expected:
            raise PolicyError(f"expected {expected!r} but found {tok!r}")
        self.pos += 1
        return tok

    def parse(self) -> Node:
        node = self.expr()
        if self.peek() is not None:
            raise PolicyError(f"unexpected token {self.peek()!r}")
        return node

    def expr(self) -> Node:
        parts = [self.and_expr()]
        while (self.peek() or "").lower() == "or":
            self.take()
            parts.append(self.and_expr())
        return parts[0] if len(parts) == 1 else self.tree.make_gate(1, parts)

    def and_expr(self) -> Node:
        parts = [self.atom()]
        while (self.peek() or "").lower() == "and":
            self.take()
            parts.append(self.atom())
        return parts[0] if len(parts) == 1 else self.tree.make_gate(len(parts), parts)

    def atom(self) -> Node:
        tok = self.peek()
        if tok is None:
            raise PolicyError("unexpected end of policy")
        if tok == "(":
            self.take()
            node = self.expr()
            self.take(")")
            return node
        if tok.startswith("@"):
            label = self.take()[1:].lower()
            self.take("(")
            node = self.expr()
            self.take(")")
            if node.label is not None:
                raise PolicyError(f"node already labelled @{node.label}; cannot also be @{label}")
            node.label = label
            return node
        if tok in (")", ","):
            raise PolicyError(f"unexpected {tok!r}")
        if tok.isdigit() and (self.toks[self.pos + 1:self.pos + 2] or [""])[0].lower() == "of":
            t = int(self.take())
            self.take("of")
            self.take("(")
            children = [self.expr()]
            while self.peek() == ",":
                self.take()
                children.append(self.expr())
            self.take(")")
            if not 1 <= t <= len(children):
                raise PolicyError(f"threshold {t} of {len(children)} is impossible")
            return self.tree.make_gate(t, children)
        if tok.lower() in KEYWORDS:
            raise PolicyError(f"keyword {tok!r} used where an attribute was expected")
        return self.tree.make_leaf(self.take())


# ----------------------------------------------------------------------------------------------
# Symbolic planner: what can an attribute set reach? (no cryptography involved)
# ----------------------------------------------------------------------------------------------
@dataclass
class Plan:
    """Result of planning decryption for one attribute set.

    up        node ids satisfied bottom-up (normal "the policy is satisfied" sense)
    from_top  node ids NOT satisfied bottom-up, whose secret q(0) is still derivable because the
              parent gate's polynomial is fully known (hierarchy derivation)
    det       gate ids whose whole polynomial is known (they have >= t points)
    """
    up: dict[str, bool]
    from_top: set[str]
    det: set[str]

    def known(self, node_id: str) -> bool:
        return self.up.get(node_id, False) or node_id in self.from_top


def make_plan(tree: AccessTree, attrs: set[str]) -> Plan:
    attrs = {normalize_attr(a) for a in attrs}
    up: dict[str, bool] = {}

    def bottom_up(n: Node) -> bool:
        if n.is_leaf:
            up[n.id] = n.attr in attrs
        else:
            count = sum(bottom_up(c) for c in n.children)  # evaluate *all* children
            up[n.id] = count >= n.threshold
        return up[n.id]

    bottom_up(tree.root)
    from_top: set[str] = set()
    det: set[str] = set()

    def top_down(n: Node, value_known_from_parent: bool) -> None:
        if n.is_leaf:
            return
        points = sum(up[c.id] for c in n.children) + (1 if value_known_from_parent else 0)
        if points >= n.threshold:
            det.add(n.id)
            for c in n.children:
                if not up[c.id]:
                    from_top.add(c.id)
                top_down(c, True)
        else:
            for c in n.children:
                top_down(c, False)

    top_down(tree.root, False)
    return Plan(up=up, from_top=from_top, det=det)


def accessible_levels(tree: AccessTree, attrs: set[str]) -> set[str]:
    """Labels of the levels that an attribute set can decrypt (the *effective* policy)."""
    plan = make_plan(tree, attrs)
    return {lbl for lbl, n in tree.transport_nodes().items() if plan.known(n.id)}


def satisfies(tree: AccessTree, attrs: set[str], node: Optional[Node] = None) -> bool:
    """Classic bottom-up satisfaction of the (sub)tree rooted at ``node``."""
    attrs = {normalize_attr(a) for a in attrs}

    def rec(n: Node) -> bool:
        if n.is_leaf:
            return n.attr in attrs
        return sum(rec(c) for c in n.children) >= n.threshold

    return rec(node or tree.root)


def derived_access_risks(tree: AccessTree) -> list[str]:
    """Find levels whose secret can be *derived* by users who do not satisfy the level's own policy.

    The paper's Decrypt only uses the subtree under a level, but the mathematics allows more: a
    user who satisfies a gate through *other* children learns that gate's whole polynomial, and
    so the secret of every child, including children the user does not satisfy. For an AND gate
    (t == n) this is harmless: satisfying the gate means satisfying every child. For a gate with
    t < n it hands the child's level to users outside the child's own policy. For example,
    under ``@top(@a(x) or y)`` a user holding only ``y`` can read ``@a``.

    A level is therefore *safe* when every proper ancestor gate is an AND gate. This returns a
    human-readable message for every level that is not. The check is conservative: it can warn
    about a tree whose attributes overlap in a way that happens to hide the problem.
    """
    risks: list[str] = []
    parents = tree.parents()
    for label, node in tree.transport_nodes().items():
        cur, bad = node, None
        while cur.id in parents:
            par, _ = parents[cur.id]
            if par.threshold < len(par.children):
                bad = par
                break
            cur = par
        if bad is not None:
            risks.append(f"level @{label} sits under gate {bad.id} "
                         f"({bad.threshold}-of-{len(bad.children)}): users who satisfy that gate "
                         f"through other branches can derive @{label} without its own policy")
    return risks
