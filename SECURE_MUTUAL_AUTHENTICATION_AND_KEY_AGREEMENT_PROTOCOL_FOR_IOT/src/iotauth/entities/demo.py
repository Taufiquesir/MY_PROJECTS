"""End-to-end demo over real TCP sockets, each entity in its own process.

    python -m iotauth.entities.demo                 # both schemes
    python -m iotauth.entities.demo --scheme old

Story: provision -> start BS and CH processes -> SN authenticates and sends
encrypted readings -> attacker replays the sniffed login -> stop everything.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import socket
import subprocess
import sys
import time

from .attacker import replay
from .net import STATE_DIR, log
from .provision import provision
from .sensor_node import run as run_sensor


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _wait_port(port: int, timeout: float = 10.0) -> None:
    end = time.time() + timeout
    while time.time() < end:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.05)
    raise TimeoutError(f"port {port} did not open")


def run_scheme(scheme: str) -> str:
    print(f"\n{'=' * 22} {scheme.upper()} SCHEME {'=' * 22}", flush=True)
    (STATE_DIR / "capture.jsonl").unlink(missing_ok=True)   # fresh sniffer log per scheme
    bs_port, ch_port = _free_port(), _free_port()
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    py = [sys.executable, "-m"]
    procs = [
        subprocess.Popen(py + ["iotauth.entities.base_station", "--scheme", scheme, "--port", str(bs_port)], env=env),
    ]
    try:
        _wait_port(bs_port)
        procs.append(subprocess.Popen(py + ["iotauth.entities.cluster_head", "--scheme", scheme, "--id", "CH-1",
                                            "--port", str(ch_port), "--bs-port", str(bs_port)], env=env))
        _wait_port(ch_port)
        asyncio.run(run_sensor(scheme, "SN-1", "CH-1", "127.0.0.1", ch_port, 3))
        time.sleep(0.2)
        outcome = asyncio.run(replay("127.0.0.1", ch_port))
        time.sleep(0.2)
        return outcome
    finally:
        for p in procs:
            p.terminate()
            p.wait(timeout=5)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--scheme", choices=["old", "enhanced", "both"], default="both")
    a = ap.parse_args()
    provision(["SN-1", "SN-2"], ["CH-1"])
    results = {s: run_scheme(s) for s in (["old", "enhanced"] if a.scheme == "both" else [a.scheme])}
    print()
    for s, o in results.items():
        log("DEMO", f"network replay attack on {s} scheme: {o}")
