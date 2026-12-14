"""Factory provisioning (pre-deployment, over a trusted channel).

Creates .state/old.json and .state/enhanced.json with every entity's secrets.
In a real deployment each device would only ever receive its OWN secrets;
one file per scheme keeps the demo simple.

    python -m iotauth.entities.provision --sensors SN-1 SN-2 --heads CH-1
"""
from __future__ import annotations

import argparse
import json

from ..common.clock import SystemClock
from ..common.crypto import ECKeyPair, random_bytes
from ..enhanced_scheme.authentication import BaseStation, ClusterHead, SensorNode
from ..enhanced_scheme.initialization import SystemParams, initialize_base_station
from ..enhanced_scheme.key_generation import generate_node_keypair
from ..enhanced_scheme.registration import ROLE_CH, ROLE_SN, Credentials, NodeRecord
from ..old_scheme.entities import KEY_LEN, OldBaseStation, OldClusterHead, OldSensorNode
from .net import STATE_DIR


def provision(sensors, heads) -> None:
    STATE_DIR.mkdir(exist_ok=True)
    # ---- old scheme: one symmetric key per node
    keys = {i: random_bytes(KEY_LEN).hex() for i in (*sensors, *heads)}
    (STATE_DIR / "old.json").write_text(json.dumps({"keys": keys, "sensors": sensors, "heads": heads}, indent=1))
    # ---- enhanced scheme: phases 1-3
    bs = BaseStation(initialize_base_station(), SystemParams(), SystemClock())
    nodes = {}
    for nid, role in [*((h, ROLE_CH) for h in heads), *((s, ROLE_SN) for s in sensors)]:
        kp = generate_node_keypair()
        c = bs.register(nid, role, kp.public_bytes)
        nodes[nid] = {"pem": kp.to_pem().decode(), "role": role, "rs": c.rs.hex(), "epoch": c.epoch}
    state = {
        "bs": {"pem": bs.master.to_pem().decode(),
               "registry": {i: {"role": r.role, "q": r.q.hex(), "epoch": r.epoch} for i, r in bs.registry.items()}},
        "nodes": nodes,
    }
    (STATE_DIR / "enhanced.json").write_text(json.dumps(state, indent=1))
    (STATE_DIR / "capture.jsonl").unlink(missing_ok=True)


# ----------------------------------------------------------------- loaders
def load_old(role: str, node_id: str | None = None):
    st = json.loads((STATE_DIR / "old.json").read_text())
    keys = {i: bytes.fromhex(k) for i, k in st["keys"].items()}
    if role == "BS":
        return OldBaseStation(node_keys=keys)
    if role == "CH":
        return OldClusterHead(node_id, keys[node_id])
    return OldSensorNode(node_id, keys[node_id])


def load_enhanced(role: str, node_id: str | None = None, clock=None):
    st = json.loads((STATE_DIR / "enhanced.json").read_text())
    clock = clock or SystemClock()
    params = SystemParams()
    master = ECKeyPair.from_pem(st["bs"]["pem"].encode())
    if role == "BS":
        bs = BaseStation(master, params, clock)
        for i, r in st["bs"]["registry"].items():
            bs.registry[i] = NodeRecord(i, r["role"], bytes.fromhex(r["q"]), r["epoch"])
        return bs
    n = st["nodes"][node_id]
    kp = ECKeyPair.from_pem(n["pem"].encode())
    creds = Credentials(node_id, n["role"], bytes.fromhex(n["rs"]), n["epoch"], params.bs_id, master.public_bytes)
    return (ClusterHead if role == "CH" else SensorNode)(kp, creds, params, clock)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sensors", nargs="+", default=["SN-1", "SN-2"])
    ap.add_argument("--heads", nargs="+", default=["CH-1"])
    a = ap.parse_args()
    provision(a.sensors, a.heads)
    print(f"provisioned {a.heads + a.sensors} into {STATE_DIR}")
