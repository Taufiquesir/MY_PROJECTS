"""Network attacker: replays the first sniffed login message to the cluster head.

    python -m iotauth.entities.attacker --port 9001
"""
from __future__ import annotations

import argparse
import asyncio
import json

from ..common.wire import from_json
from .net import STATE_DIR, log, request


async def replay(host: str, port: int) -> str:
    lines = (STATE_DIR / "capture.jsonl").read_text().splitlines()
    login = next(from_json(json.dumps(json.loads(l)["msg"]).encode()) for l in lines
                 if json.loads(l)["msg"]["type"] in ("M1", "O1"))
    log("ATTACKER", f"replaying sniffed {login['type']} of {login['id_sn']} to {host}:{port}")
    reply = await request(host, port, login)
    if reply["type"] == "ERROR":
        log("ATTACKER", f"replay BLOCKED ({reply['reason']})")
        return "BLOCKED"
    log("ATTACKER", f"replay SUCCESS: cluster head answered with {reply['type']} (fresh keys issued for a replay)")
    return "SUCCESS"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9001)
    a = ap.parse_args()
    asyncio.run(replay(a.host, a.port))
