"""Length-prefixed JSON framing over asyncio TCP streams.

Each frame = 4-byte big-endian length + JSON body. A maximum frame size stops
a malicious peer from making us allocate gigabytes (a classic DoS edge case).
"""
from __future__ import annotations

import asyncio
import json
import struct
import sys
from pathlib import Path

from ..common.wire import from_json, to_json

MAX_FRAME = 64 * 1024
STATE_DIR = Path.cwd() / ".state"


async def send(writer: asyncio.StreamWriter, msg: dict) -> None:
    body = to_json(msg)
    writer.write(struct.pack(">I", len(body)) + body)
    await writer.drain()


async def recv(reader: asyncio.StreamReader) -> dict:
    (n,) = struct.unpack(">I", await reader.readexactly(4))
    if n > MAX_FRAME:
        raise ValueError(f"frame too large ({n} bytes)")
    return from_json(await reader.readexactly(n))


async def request(host: str, port: int, msg: dict) -> dict:
    reader, writer = await asyncio.open_connection(host, port)
    try:
        await send(writer, msg)
        return await recv(reader)
    finally:
        writer.close()


def capture(msg: dict, who: str) -> None:
    """Simulated radio sniffer: wireless traffic is heard by everyone nearby."""
    STATE_DIR.mkdir(exist_ok=True)
    with open(STATE_DIR / "capture.jsonl", "a") as f:
        f.write(json.dumps({"heard_by": who, "msg": json.loads(to_json(msg))}) + "\n")


def log(who: str, text: str) -> None:
    print(f"[{who}] {text}", flush=True)
    sys.stdout.flush()
