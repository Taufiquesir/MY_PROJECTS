"""A tiny Dolev-Yao deduction engine (symbolic model, perfect cryptography).

This is a teaching-sized cousin of what AVISPA/OFMC and ProVerif do. It
answers one question: "given everything the attacker has seen and knows,
can they BUILD term t?"

Terms
-----
    "a"                       an atom (name, key, nonce, timestamp ...)
    ("cat", t1, t2, ...)      concatenation / tuple: attacker can split and build
    ("h", t1, t2, ...)        hash or MAC (key = first argument): one-way, build only
    ("senc", k, m)            symmetric encryption: open only with k
    ("dh", (x1, x2, ...))     the EC point (x1*x2*...)*G ; ("dh", ()) is G itself.
                              Knowing point P = x*G and scalar y, the attacker can
                              compute y*P = (x*y)*G (that is exactly ECDH).

Perfect-crypto assumption: hashes cannot be inverted, encryption cannot be
opened without the key, and the attacker cannot solve the discrete log.
Computational weaknesses such as CTR malleability are OUTSIDE this model
(that is why the MITM bit-flip attack is shown by code in attacks/mitm.py).
"""
from __future__ import annotations

from collections import Counter

Term = object


def dh(*exps: str) -> tuple:
    return ("dh", tuple(sorted(exps)))


def cat(*ts) -> tuple:
    return ("cat", *ts)


def h(*ts) -> tuple:
    return ("h", *ts)


def senc(k, m) -> tuple:
    return ("senc", k, m)


class Knowledge:
    def __init__(self, initial):
        self.terms: set = set()
        for t in initial:
            self.terms.add(t)
        self._close()

    def add(self, *ts) -> None:
        self.terms.update(ts)
        self._close()

    # analysis: split everything that can be split, until nothing changes
    def _close(self) -> None:
        changed = True
        while changed:
            changed = False
            for t in list(self.terms):
                new = []
                if isinstance(t, tuple) and t[0] == "cat":
                    new = list(t[1:])
                elif isinstance(t, tuple) and t[0] == "senc" and self.can_build(t[1]):
                    new = [t[2]]
                for n in new:
                    if n not in self.terms:
                        self.terms.add(n)
                        changed = True

    # synthesis: can the attacker build t from what they know?
    def can_build(self, t) -> bool:
        if t in self.terms:
            return True
        if isinstance(t, str):
            return False
        op = t[0]
        if op in ("cat", "h"):
            return all(self.can_build(x) for x in t[1:])
        if op == "senc":
            return self.can_build(t[1]) and self.can_build(t[2])
        if op == "dh":
            want = Counter(t[1])
            if not want:
                return True                     # the generator G is public
            # start from a known point x*G (or from G) and multiply by known scalars
            starts = [Counter(p[1]) for p in self.terms if isinstance(p, tuple) and p[0] == "dh"] + [Counter()]
            for have in starts:
                rest = want - have
                if not (have - want) and all(s in self.terms for s in rest.elements()):
                    return True
            return False
        raise ValueError(f"unknown operator {op}")


def explain(goal_ok: bool) -> str:
    return "ATTACK FOUND" if goal_ok else "SAFE"
