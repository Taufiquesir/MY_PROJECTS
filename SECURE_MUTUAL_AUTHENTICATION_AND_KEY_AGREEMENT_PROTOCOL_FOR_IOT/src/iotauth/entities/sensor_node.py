"""Sensor node client: authenticate to a cluster head, then send encrypted readings.

    python -m iotauth.entities.sensor_node --scheme enhanced --id SN-1 --ch CH-1 --port 9001 --readings 3
"""
from __future__ import annotations

import argparse
import asyncio
import random
import time

from .net import log, recv, send
from .provision import load_enhanced, load_old


async def run(scheme: str, node_id: str, ch_id: str, host: str, port: int, readings: int) -> bool:
    sn = load_enhanced("SN", node_id) if scheme == "enhanced" else load_old("SN", node_id)
    reader, writer = await asyncio.open_connection(host, port)
    try:
        t0 = time.perf_counter()
        if scheme == "enhanced":
            await send(writer, sn.start_auth(ch_id))
            m4 = await recv(reader)
            if m4["type"] == "ERROR":
                log(node_id, f"authentication FAILED: {m4['reason']}")
                return False
            await send(writer, sn.on_m4(m4))
            ok = await recv(reader)
            if ok["type"] != "OK":
                log(node_id, f"key confirmation FAILED: {ok}")
                return False
            log(node_id, f"mutually authenticated with {ch_id}, session key agreed "
                         f"({(time.perf_counter() - t0) * 1000:.1f} ms incl. network)")
        else:
            await send(writer, sn.start_join())
            o4 = await recv(reader)
            if o4["type"] == "ERROR":
                log(node_id, f"join FAILED: {o4['reason']}")
                return False
            sn.on_o4(o4)
            log(node_id, f"joined {sn.ch_id} (old scheme: no mutual authentication, no session key)")
        for _ in range(readings):
            reading = f"temperature={random.uniform(18, 30):.1f}C".encode()
            await send(writer, sn.seal_data(reading))
            ack = await recv(reader)
            log(node_id, f"sent encrypted reading -> {ack['type']}")
        return True
    finally:
        writer.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--scheme", choices=["old", "enhanced"], default="enhanced")
    ap.add_argument("--id", default="SN-1")
    ap.add_argument("--ch", default="CH-1")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9001)
    ap.add_argument("--readings", type=int, default=3)
    a = ap.parse_args()
    asyncio.run(run(a.scheme, a.id, a.ch, a.host, a.port, a.readings))
