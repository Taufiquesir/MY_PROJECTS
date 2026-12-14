"""Base station server.  python -m iotauth.entities.base_station --scheme enhanced --port 9000"""
from __future__ import annotations

import argparse
import asyncio

from .net import log, recv, send
from .provision import load_enhanced, load_old


async def serve(scheme: str, host: str, port: int) -> None:
    bs = load_enhanced("BS") if scheme == "enhanced" else load_old("BS")
    handler = bs.on_m2 if scheme == "enhanced" else bs.on_o2

    async def on_conn(reader, writer):
        try:
            msg = await recv(reader)
            try:
                reply = handler(msg)
                log("BS", f"{msg['type']} from {msg.get('id_ch')}: accepted, {reply['type']} sent")
            except Exception as exc:  # noqa: BLE001 - a server must never crash on input
                reason = getattr(exc, "reason", f"{type(exc).__name__}: {exc}")
                log("BS", f"{msg.get('type')} REJECTED: {reason}")
                reply = {"type": "ERROR", "reason": reason}
            await send(writer, reply)
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()

    server = await asyncio.start_server(on_conn, host, port)
    log("BS", f"{scheme} base station listening on {host}:{port}")
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--scheme", choices=["old", "enhanced"], default="enhanced")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9000)
    a = ap.parse_args()
    asyncio.run(serve(a.scheme, a.host, a.port))
