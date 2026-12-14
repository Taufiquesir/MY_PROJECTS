"""Bilinear-pairing backend.

Everything else in the package talks to a :class:`PairingGroup`, never to a library directly.
That keeps the scheme code readable (``grp.g1_mul(P, k)``) and lets the backend change:

* ``arkworks`` (default): ``py_arkworks_bls12381``, Rust bindings to arkworks BLS12-381.
  It is fast (about 1 ms per pairing).
* ``pyecc`` (fallback): ``py_ecc``, pure Python BLS12-381. It is roughly 400× slower, but it
  installs anywhere.

Choose with the environment variable ``EHCPABE_BACKEND=arkworks|pyecc``.

Conventions
-----------
* Scalars are plain Python ``int`` values reduced mod ``grp.order`` (the prime ``r``).
* ``e : G1 × G2 → GT`` is asymmetric (Type-3). There is no efficient map between G1 and G2, so
  every equation must pair a G1 element with a G2 element.
* GT is written multiplicatively: ``gt_mul`` multiplies and ``gt_pow`` exponentiates.
"""
from __future__ import annotations

import hashlib
import os
import secrets
from functools import lru_cache

#: Prime order r of G1, G2 and GT for BLS12-381 (255 bits).
BLS12_381_ORDER = 0x73EDA753299D7D483339D80809A1D80553BDA402FFFE5BFEFFFFFFFF00000001

#: Domain-separation tag for hashing attributes to G2 (RFC 9380 §3.1).
ATTR_DST = b"EHCPABE-V01-CS01-with-BLS12381G2_XMD:SHA-256_SSWU_RO_"


class PairingGroup:
    """Abstract interface. See the subclasses for the two concrete backends."""

    name = "abstract"
    order = BLS12_381_ORDER
    G1_BYTES = 48  # compressed G1 point
    G2_BYTES = 96  # compressed G2 point

    # ---- scalars -------------------------------------------------------------------------
    def random_scalar(self, nonzero: bool = True) -> int:
        """Uniform element of Zr (or Zr* when ``nonzero``), from the OS CSPRNG."""
        if nonzero:
            return secrets.randbelow(self.order - 1) + 1
        return secrets.randbelow(self.order)

    def inv(self, k: int) -> int:
        if k % self.order == 0:
            raise ZeroDivisionError("0 has no inverse mod r")
        return pow(k, -1, self.order)

    # ---- the rest is backend specific ---------------------------------------------------------
    def g1(self): raise NotImplementedError
    def g2(self): raise NotImplementedError
    def g1_mul(self, p, k: int): raise NotImplementedError
    def g2_mul(self, p, k: int): raise NotImplementedError
    def g1_add(self, p, q): raise NotImplementedError
    def g2_add(self, p, q): raise NotImplementedError
    def g1_neg(self, p): raise NotImplementedError
    def hash_to_g2(self, msg: bytes): raise NotImplementedError
    def pair(self, p1, p2): raise NotImplementedError
    def multi_pair(self, p1s, p2s): raise NotImplementedError
    def gt_one(self): raise NotImplementedError
    def gt_mul(self, a, b): raise NotImplementedError
    def gt_pow(self, a, k: int): raise NotImplementedError
    def gt_eq(self, a, b) -> bool: raise NotImplementedError
    def gt_to_bytes(self, a) -> bytes: raise NotImplementedError
    def g1_to_bytes(self, p) -> bytes: raise NotImplementedError
    def g2_to_bytes(self, p) -> bytes: raise NotImplementedError
    def g1_from_bytes(self, b: bytes): raise NotImplementedError
    def g2_from_bytes(self, b: bytes): raise NotImplementedError

    def gt_inv(self, a):
        # GT has prime order r, so a^(r-1) = a^(-1).
        return self.gt_pow(a, self.order - 1)


# =============================================================================================
# Backend 1: arkworks (Rust)
# =============================================================================================
class ArkworksGroup(PairingGroup):
    name = "arkworks"

    def __init__(self):
        import py_arkworks_bls12381 as ark  # imported lazily so the fallback works without it
        self._ark = ark
        self._g1 = ark.G1Point()  # default constructor = standard generator
        self._g2 = ark.G2Point()

    def _sc(self, k: int):
        return self._ark.Scalar(k % self.order)

    def g1(self): return self._g1
    def g2(self): return self._g2
    def g1_mul(self, p, k): return p * self._sc(k)
    def g2_mul(self, p, k): return p * self._sc(k)
    def g1_add(self, p, q): return p + q
    def g2_add(self, p, q): return p + q
    def g1_neg(self, p): return -p

    def hash_to_g2(self, msg: bytes):
        return self._ark.G2Point.hash_to_curve(ATTR_DST, msg)

    def pair(self, p1, p2): return self._ark.GT.pairing(p1, p2)

    def multi_pair(self, p1s, p2s):
        # Π e(p1s[i], p2s[i]), with one shared final exponentiation (faster than separate calls).
        return self._ark.GT.multi_pairing(list(p1s), list(p2s))

    def gt_one(self): return self._ark.GT.one()
    def gt_mul(self, a, b): return a * b

    def gt_pow(self, a, k: int):
        """Fixed-window (4-bit) square-and-multiply. The binding has no GT^scalar operation."""
        k %= self.order
        if k == 0:
            return self._ark.GT.one()
        table = [self._ark.GT.one(), a]
        for _ in range(14):
            table.append(table[-1] * a)
        result = None
        for shift in range((k.bit_length() + 3) // 4 * 4 - 4, -1, -4):
            if result is not None:
                result = result * result
                result = result * result
                result = result * result
                result = result * result
            nib = (k >> shift) & 0xF
            if result is None:
                result = table[nib]
            elif nib:
                result = result * table[nib]
        return result

    def gt_eq(self, a, b): return a == b
    def gt_to_bytes(self, a) -> bytes: return bytes.fromhex(str(a))  # 576 bytes (Fp12)
    def g1_to_bytes(self, p) -> bytes: return bytes(p.to_compressed_bytes())
    def g2_to_bytes(self, p) -> bytes: return bytes(p.to_compressed_bytes())

    def g1_from_bytes(self, b: bytes):
        # from_compressed_bytes checks that the point is on the curve AND in the prime-order
        # subgroup, which blocks invalid-curve and small-subgroup attacks.
        try:
            return self._ark.G1Point.from_compressed_bytes(bytes(b))
        except Exception as exc:
            raise ValueError(f"invalid G1 point encoding: {exc}") from None

    def g2_from_bytes(self, b: bytes):
        try:
            return self._ark.G2Point.from_compressed_bytes(bytes(b))
        except Exception as exc:
            raise ValueError(f"invalid G2 point encoding: {exc}") from None


# =============================================================================================
# Backend 2: py_ecc (pure Python fallback)
# =============================================================================================
class PyEccGroup(PairingGroup):
    name = "pyecc"

    def __init__(self):
        from py_ecc import optimized_bls12_381 as o
        from py_ecc.bls import hash_to_curve as h2c
        from py_ecc.bls import point_compression as pc
        self._o, self._h2c, self._pc = o, h2c, pc

    def g1(self): return self._o.G1
    def g2(self): return self._o.G2
    def g1_mul(self, p, k): return self._o.multiply(p, k % self.order)
    def g2_mul(self, p, k): return self._o.multiply(p, k % self.order)
    def g1_add(self, p, q): return self._o.add(p, q)
    def g2_add(self, p, q): return self._o.add(p, q)
    def g1_neg(self, p): return self._o.neg(p)
    def hash_to_g2(self, msg): return self._h2c.hash_to_G2(msg, ATTR_DST, hashlib.sha256)
    # py_ecc's pairing takes (G2, G1); we keep the (G1, G2) order used everywhere else.
    def pair(self, p1, p2): return self._o.pairing(p2, p1)

    def multi_pair(self, p1s, p2s):
        acc = self._o.FQ12.one()
        for a, b in zip(p1s, p2s):
            acc = acc * self._o.pairing(b, a, final_exponentiate=False)
        return self._o.final_exponentiate(acc)

    def gt_one(self): return self._o.FQ12.one()
    def gt_mul(self, a, b): return a * b
    def gt_pow(self, a, k): return a ** (k % self.order)
    def gt_eq(self, a, b): return a == b

    def gt_to_bytes(self, a) -> bytes:
        return b"".join(int(c).to_bytes(48, "big") for c in a.coeffs)

    def g1_to_bytes(self, p): return self._pc.compress_G1(p).to_bytes(48, "big")

    def g2_to_bytes(self, p):
        z1, z2 = self._pc.compress_G2(p)
        return z1.to_bytes(48, "big") + z2.to_bytes(48, "big")

    def g1_from_bytes(self, b):
        try:
            p = self._pc.decompress_G1(self._pc.G1Compressed(int.from_bytes(bytes(b), "big")))
        except Exception as exc:
            raise ValueError(f"invalid G1 point encoding: {exc}") from None
        if not self._o.is_inf(self._o.multiply(p, self.order)):
            raise ValueError("G1 point not in prime-order subgroup")
        return p

    def g2_from_bytes(self, b):
        b = bytes(b)
        try:
            p = self._pc.decompress_G2((self._pc.G1Compressed(int.from_bytes(b[:48], "big")),
                                        self._pc.G1Compressed(int.from_bytes(b[48:], "big"))))
        except Exception as exc:
            raise ValueError(f"invalid G2 point encoding: {exc}") from None
        if not self._o.is_inf(self._o.multiply(p, self.order)):
            raise ValueError("G2 point not in prime-order subgroup")
        return p


_BACKENDS = {"arkworks": ArkworksGroup, "pyecc": PyEccGroup}


@lru_cache(maxsize=None)
def get_group(name: str | None = None) -> PairingGroup:
    """Return the (cached) pairing group. Default: $EHCPABE_BACKEND, else arkworks, else pyecc."""
    name = name or os.environ.get("EHCPABE_BACKEND")
    if name:
        if name not in _BACKENDS:
            raise ValueError(f"unknown backend {name!r}; choose from {sorted(_BACKENDS)}")
        return _BACKENDS[name]()
    try:
        return ArkworksGroup()
    except ImportError:
        return PyEccGroup()
