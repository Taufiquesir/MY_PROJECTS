"""Data types: PublicKey, MasterKey, SecretKey, Ciphertext, OwnerState, with JSON (de)serialisation.

Binary values (curve points, AEAD blobs) are base64 inside JSON. Deserialisation re-checks that
every point is on the curve and in the prime-order subgroup (see ``pairing.py``).
"""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from typing import Optional

from .pairing import PairingGroup, get_group
from .policy import AccessTree, normalize_attr


def b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def unb64(s: str) -> bytes:
    return base64.b64decode(s.encode(), validate=True)


# ----------------------------------------------------------------------------------------------
@dataclass
class PublicKey:
    """PK = (g1, g2, h = g1^β, g1^α). Y = e(g1, g2)^α is derived with one pairing and cached.

    (Publishing g1^α instead of Y is an implementation detail: the Rust binding cannot rebuild a
    GT element from bytes. See DESIGN.md §6.)
    """
    h: object
    g1_alpha: object
    _Y: object = field(default=None, repr=False)

    def Y(self, grp: Optional[PairingGroup] = None):
        if self._Y is None:
            grp = grp or get_group()
            self._Y = grp.pair(self.g1_alpha, grp.g2())
        return self._Y

    def to_dict(self) -> dict:
        g = get_group()
        return {"type": "EHCPABE-PK", "backend": g.name,
                "h": b64(g.g1_to_bytes(self.h)), "g1_alpha": b64(g.g1_to_bytes(self.g1_alpha))}

    @classmethod
    def from_dict(cls, d: dict) -> "PublicKey":
        g = get_group()
        return cls(h=g.g1_from_bytes(unb64(d["h"])), g1_alpha=g.g1_from_bytes(unb64(d["g1_alpha"])))


@dataclass
class MasterKey:
    """MSK = (α, β). Only the Attribute Authority ever holds this."""
    alpha: int
    beta: int

    def to_dict(self) -> dict:
        return {"type": "EHCPABE-MSK", "alpha": hex(self.alpha), "beta": hex(self.beta)}

    @classmethod
    def from_dict(cls, d: dict) -> "MasterKey":
        return cls(alpha=int(d["alpha"], 16), beta=int(d["beta"], 16))


@dataclass
class SecretKey:
    """SK = (S, D = g2^((α+r)/β), {D_j = g2^r H(j)^(r_j), D'_j = g1^(r_j)} for j ∈ S)."""
    key_id: str
    D: object
    comps: dict[str, tuple[object, object]]   # attr -> (D_j ∈ G2, D'_j ∈ G1)

    @property
    def attrs(self) -> set[str]:
        return set(self.comps)

    def to_dict(self) -> dict:
        g = get_group()
        return {"type": "EHCPABE-SK", "key_id": self.key_id, "D": b64(g.g2_to_bytes(self.D)),
                "comps": {a: [b64(g.g2_to_bytes(dj)), b64(g.g1_to_bytes(dpj))]
                          for a, (dj, dpj) in sorted(self.comps.items())}}

    @classmethod
    def from_dict(cls, d: dict) -> "SecretKey":
        g = get_group()
        return cls(key_id=d["key_id"], D=g.g2_from_bytes(unb64(d["D"])),
                   comps={normalize_attr(a): (g.g2_from_bytes(unb64(v[0])),
                                               g.g1_from_bytes(unb64(v[1])))
                          for a, v in d["comps"].items()})


# ----------------------------------------------------------------------------------------------
@dataclass
class LevelCT:
    """Ciphertext part of one hierarchy level (one file)."""
    node_id: str        # its transport node in the tree
    C: object           # h^(s_i) ∈ G1
    wrapped_dek: bytes  # AES-GCM(KEK_i, DEK_i)
    body: bytes         # AES-GCM(DEK_i, file)
    name: str = ""      # file name, public metadata (authenticated through the AAD)


@dataclass
class Ciphertext:
    ct_id: bytes                                  # 16 random bytes; binds keys to this CT
    tree: AccessTree                              # PUBLIC policy (CP-ABE policies are not hidden)
    leaves: dict[str, tuple[object, object]]      # leaf node id -> (C_y ∈ G1, C'_y ∈ G2)
    levels: dict[str, LevelCT]                    # label -> level

    def copy(self) -> "Ciphertext":
        return Ciphertext(ct_id=self.ct_id, tree=self.tree.copy(), leaves=dict(self.leaves),
                          levels={k: LevelCT(**vars(v)) for k, v in self.levels.items()})

    # ---- size accounting (what the cloud has to store) --------------------------------------
    def size_breakdown(self) -> dict[str, int]:
        g = get_group()
        leaf_bytes = len(self.leaves) * (g.G1_BYTES + g.G2_BYTES)
        hdr = sum(g.G1_BYTES + len(lv.wrapped_dek) for lv in self.levels.values())
        body = sum(len(lv.body) for lv in self.levels.values())
        tree = len(json.dumps(self.tree.to_dict(), separators=(",", ":")).encode())
        return {"leaf_components": leaf_bytes, "level_headers": hdr, "bodies": body,
                "policy_tree": tree, "ct_id": len(self.ct_id),
                "abe_overhead": leaf_bytes + hdr,   # the cryptographic header (no file bodies)
                "total": leaf_bytes + hdr + body + tree + len(self.ct_id)}

    # ---- serialisation ---------------------------------------------------------------------
    def to_dict(self) -> dict:
        g = get_group()
        return {
            "type": "EHCPABE-CT", "ct_id": self.ct_id.hex(), "tree": self.tree.to_dict(),
            "leaves": {nid: [b64(g.g1_to_bytes(c)), b64(g.g2_to_bytes(cp))]
                       for nid, (c, cp) in self.leaves.items()},
            "levels": {lbl: {"node_id": lv.node_id, "C": b64(g.g1_to_bytes(lv.C)),
                             "wrapped_dek": b64(lv.wrapped_dek), "body": b64(lv.body),
                             "name": lv.name}
                       for lbl, lv in self.levels.items()},
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Ciphertext":
        g = get_group()
        tree = AccessTree.from_dict(d["tree"])
        ct = cls(
            ct_id=bytes.fromhex(d["ct_id"]), tree=tree,
            leaves={nid: (g.g1_from_bytes(unb64(v[0])), g.g2_from_bytes(unb64(v[1])))
                    for nid, v in d["leaves"].items()},
            levels={lbl: LevelCT(node_id=v["node_id"], C=g.g1_from_bytes(unb64(v["C"])),
                                 wrapped_dek=unb64(v["wrapped_dek"]), body=unb64(v["body"]),
                                 name=v.get("name", ""))
                    for lbl, v in d["levels"].items()})
        ct.check_consistency()
        return ct

    def check_consistency(self) -> None:
        """Structural checks: every leaf has components and every level points at its node."""
        from .errors import IntegrityError
        leaf_ids = {n.id for n in self.tree.leaves()}
        if set(self.leaves) != leaf_ids:
            raise IntegrityError("leaf components do not match the policy tree")
        tnodes = self.tree.transport_nodes()
        if set(self.levels) != set(tnodes):
            raise IntegrityError("levels do not match the labelled nodes of the tree")
        for lbl, lv in self.levels.items():
            if tnodes[lbl].id != lv.node_id:
                raise IntegrityError(f"level @{lbl} points at the wrong node")


@dataclass
class OwnerState:
    """PRIVATE to the data owner. Needed only to *extend* a ciphertext later.

    polys: node id -> polynomial coefficients (polys[x][0] = q_x(0), the node's secret)
    deks:  label -> the level's data-encryption key (to re-wrap it after a minor update)

    Anyone holding this can decrypt everything in the ciphertext, so store it like a private key.
    """
    ct_id: bytes
    polys: dict[str, list[int]]
    deks: dict[str, bytes]

    def copy(self) -> "OwnerState":
        return OwnerState(self.ct_id, {k: list(v) for k, v in self.polys.items()}, dict(self.deks))

    def seal(self, key: bytes) -> bytes:
        """Encrypt the state with a 32-byte owner key (AES-256-GCM), so it can be stored next to
        the ciphertext in the cloud. The paper does this for its σ values (its "C_σ"). Only the
        holder of ``key`` can open it, and the ciphertext id is authenticated.
        """
        from .symmetric import aead_encrypt
        return aead_encrypt(key, json.dumps(self.to_dict()).encode(),
                            b"EHCPABE/v1/owner-state|" + self.ct_id)

    @classmethod
    def unseal(cls, key: bytes, blob: bytes, ct_id: bytes) -> "OwnerState":
        """Inverse of :meth:`seal`. Raises IntegrityError for a wrong key or a tampered blob."""
        from .symmetric import aead_decrypt
        state = cls.from_dict(json.loads(aead_decrypt(
            key, blob, b"EHCPABE/v1/owner-state|" + ct_id)))
        return state

    def to_dict(self) -> dict:
        return {"type": "EHCPABE-OWNER-STATE", "ct_id": self.ct_id.hex(),
                "polys": {k: [hex(c) for c in v] for k, v in self.polys.items()},
                "deks": {k: b64(v) for k, v in self.deks.items()}}

    @classmethod
    def from_dict(cls, d: dict) -> "OwnerState":
        return cls(bytes.fromhex(d["ct_id"]),
                   {k: [int(c, 16) for c in v] for k, v in d["polys"].items()},
                   {k: unb64(v) for k, v in d["deks"].items()})


def dumps(obj) -> str:
    return json.dumps(obj.to_dict(), indent=1)
