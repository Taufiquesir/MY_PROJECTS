"""Messages on the wire.

A protocol message is a plain ``dict`` with a ``"type"`` key and fields whose
values are ``bytes``, ``str`` or ``int`` (nested dicts allowed).

* :func:`payload_size` counts the bytes a compact binary protocol would send
  (sum of field sizes). This is what we report as *communication cost*.
* :func:`to_json` / :func:`from_json` serialise for the TCP demo. bytes are
  tagged as ``{"$b": "<hex>"}`` so they survive JSON round-trips exactly.
"""
from __future__ import annotations

import json
from typing import Any


def payload_size(msg: Any) -> int:
    if isinstance(msg, dict):
        return sum(payload_size(v) for k, v in msg.items() if k != "type")
    if isinstance(msg, (bytes, bytearray)):
        return len(msg)
    if isinstance(msg, str):
        return len(msg.encode())
    if isinstance(msg, bool):
        return 1
    if isinstance(msg, int):
        return 8
    if msg is None:
        return 0
    raise TypeError(type(msg))


def _enc(v: Any) -> Any:
    if isinstance(v, (bytes, bytearray)):
        return {"$b": bytes(v).hex()}
    if isinstance(v, dict):
        return {k: _enc(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_enc(x) for x in v]
    return v


def _dec(v: Any) -> Any:
    if isinstance(v, dict):
        if set(v) == {"$b"}:
            return bytes.fromhex(v["$b"])
        return {k: _dec(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_dec(x) for x in v]
    return v


def to_json(msg: dict) -> bytes:
    return json.dumps(_enc(msg), separators=(",", ":")).encode()


def from_json(data: bytes) -> dict:
    obj = _dec(json.loads(data))
    if not isinstance(obj, dict) or "type" not in obj:
        raise ValueError("message must be an object with a 'type'")
    return obj


def field(msg: dict, name: str, kind: type) -> Any:
    """Fetch a required field with a type check (malformed input -> ValueError)."""
    if name not in msg:
        raise ValueError(f"missing field {name!r}")
    v = msg[name]
    if kind is int and isinstance(v, bool):
        raise ValueError(f"field {name!r} must be int")
    if not isinstance(v, kind):
        raise ValueError(f"field {name!r} must be {kind.__name__}")
    return v
