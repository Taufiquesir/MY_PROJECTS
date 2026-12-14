"""Cluster head server (talks to sensors, and to the BS as a client).

    python -m iotauth.entities.cluster_head --scheme enhanced --id CH-1 --port 9001 --bs-port 9000
"""
from __future__ import annotations

import argparse
import asyncio

from ..common.errors import ProtocolError
from .net import capture, log, recv, request, send
from .provision import load_enhanced, load_old


async def serve(scheme: str, node_id: str, host: str, port: int, bs_host: str, bs_port: int) -> None:
    ch = load_enhanced("CH", node_id) if scheme == "enhanced" else load_old("CH", node_id)

    async def via_bs(msg: dict) -> dict:
        reply = await request(bs_host, bs_port, msg)
        if reply["type"] == "ERROR":
            raise ProtocolError(reply["reason"], "from BS")
        return reply

    login, confirm = ("M1", "M5") if scheme == "enhanced" else ("O1", None)

    async def handle(msg: dict) -> dict:
        t = msg["type"]
        if t == login and scheme == "enhanced":
            return ch.on_m3(await via_bs(ch.on_m1(msg)))
        if t == login:
            return ch.on_o3(await via_bs(ch.on_o1(msg)))
        if t == confirm:
            return ch.on_m5(msg)
        if t == "DATA":
            reading = ch.open_data(msg)
            log(node_id, f"reading from {msg['id_sn']}: {reading.decode(errors='replace')}")
            return {"type": "ACK", "seq": msg.get("seq", 0)}
        raise ProtocolError("unknown-type", t)

    async def on_conn(reader, writer):
        try:
            while True:
                msg = await recv(reader)
                capture(msg, node_id)
                try:
                    reply = await handle(msg)
                except Exception as exc:  # noqa: BLE001 - a server must never crash on input
                    reason = getattr(exc, "reason", f"{type(exc).__name__}: {exc}")
                    log(node_id, f"{msg.get('type')} from {msg.get('id_sn')} REJECTED: {reason}")
                    reply = {"type": "ERROR", "reason": reason}
                capture(reply, node_id)
                await send(writer, reply)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()

    server = await asyncio.start_server(on_conn, host, port)
    log(node_id, f"{scheme} cluster head listening on {host}:{port} (BS at {bs_host}:{bs_port})")
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--scheme", choices=["old", "enhanced"], default="enhanced")
    ap.add_argument("--id", default="CH-1")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9001)
    ap.add_argument("--bs-host", default="127.0.0.1")
    ap.add_argument("--bs-port", type=int, default=9000)
    a = ap.parse_args()
    asyncio.run(serve(a.scheme, a.id, a.host, a.port, a.bs_host, a.bs_port))
