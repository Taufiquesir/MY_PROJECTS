"""Unambiguous encoding of several values into one byte string.

Why this file exists
--------------------
Protocols constantly compute things like ``H(ID || T1 || R)``. If ``||`` were a
plain concatenation, two *different* inputs could produce the *same* bytes:

    "ab" || "c"  ==  "a" || "bc"   ->  both are b"abc"

An attacker can abuse that ambiguity to make a MAC computed over one set of
fields verify over another set. We therefore length-prefix every field:
each part is written as a 4-byte big-endian length followed by the bytes.
"""
from __future__ import annotations

import struct
from typing import Union

Part = Union[bytes, bytearray, str, int]


def to_bytes(part: Part) -> bytes:
    """Convert one field to bytes in a fixed, documented way."""
    if isinstance(part, (bytes, bytearray)):
        return bytes(part)
    if isinstance(part, str):
        return part.encode("utf-8")
    if isinstance(part, bool):  # bool is a subclass of int: reject it explicitly
        raise TypeError("booleans are not valid protocol fields")
    if isinstance(part, int):
        if part < 0:
            raise ValueError("negative integers are not valid protocol fields")
        return part.to_bytes(8, "big")  # timestamps in ms fit easily in 64 bits
    raise TypeError(f"cannot encode {type(part).__name__}")


def encode(*parts: Part) -> bytes:
    """Length-prefixed concatenation: len(p1)|p1|len(p2)|p2|..."""
    out = bytearray()
    for p in parts:
        data = to_bytes(p)
        out += struct.pack(">I", len(data))
        out += data
    return bytes(out)


def decode(blob: bytes) -> list[bytes]:
    """Inverse of :func:`encode`. Raises ValueError on malformed input."""
    parts: list[bytes] = []
    i = 0
    while i < len(blob):
        if i + 4 > len(blob):
            raise ValueError("truncated length prefix")
        (n,) = struct.unpack(">I", blob[i : i + 4])
        i += 4
        if i + n > len(blob):
            raise ValueError("truncated field")
        parts.append(blob[i : i + n])
        i += n
    return parts
