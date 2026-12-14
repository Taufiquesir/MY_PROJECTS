"""Old scheme: pre-loaded keys + static join token + CTR key transport.

Pre-deployment (done in a factory, before the nodes are deployed)
-----------------------------------------------------------------
BS stores a table   ID_i -> K_i   (one 16-byte key per node, shared with BS)
Node i stores       ID_i, K_i

Join phase (sensor node SN joins the cluster of cluster head CH)
----------------------------------------------------------------
O1  SN -> CH : JOIN, ID_SN, A_SN            with A_SN = H(ID_SN || K_SN)
O2  CH -> BS : ID_CH, ID_SN, A_SN           (CH just forwards; CH not authenticated)
    BS       : check A_SN == H(ID_SN || K_SN); allocate a record; K_SC = random
O3  BS -> CH : ID_SN, E_{K_CH}(K_SC), Blob  with Blob = E_{K_SN}(K_SC || ID_CH)
O4  CH -> SN : ID_CH, Blob
    SN       : decrypt Blob with K_SN, install K_SC
Data        : SN -> CH : ID_SN, E_{K_SC}(reading)         (E = AES-CTR, no MAC)

The design flaws (each one is exploited by a script in attacks/):
  F1  A_SN is the same in every run (no nonce/timestamp)     -> replay
  F2  O2 does not prove CH's identity, A_SN can be re-used    -> impersonation
  F3  BS spends a key-pool slot on every valid-looking O2     -> DoS
  F4  SN checks nothing about who sent O4 or when             -> no mutual authentication
  F5  K_SC is transported under the long-term K_SN, no DH     -> no session key agreement / no forward secrecy
  F6  CTR without MAC on data                                 -> undetected tampering (MITM)
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..common.crypto import H, ctr_decrypt, ctr_encrypt, random_bytes
from ..common.errors import AuthenticationError, ResourceError, StateError
from ..common.wire import field as fld

KEY_LEN = 16


@dataclass
class OldBaseStation:
    """Hands out pairwise keys from a finite key pool ("multiple-key distribution").

    The BS cannot tell a rebooted node re-joining from a replayed request (F1),
    so every valid-looking join consumes a fresh slot of the pool (F3).
    """

    node_keys: dict[str, bytes]                      # ID -> K_i (pre-loaded)
    max_records: int = 64                            # key-pool size of a constrained BS/gateway
    records: list[tuple[str, str, bytes]] = field(default_factory=list)   # (ID_SN, ID_CH, K_SC)
    work_done: int = 0                               # number of key generations performed

    def on_o2(self, o2: dict) -> dict:
        id_ch = fld(o2, "id_ch", str)
        id_sn = fld(o2, "id_sn", str)
        a_sn = fld(o2, "a_sn", bytes)
        k_sn = self.node_keys.get(id_sn)
        if k_sn is None or H(id_sn, k_sn) != a_sn:          # F1: static token, no freshness
            raise AuthenticationError("bad-token", id_sn)
        k_ch = self.node_keys.get(id_ch)                    # F2: no proof that the sender IS id_ch
        if k_ch is None:
            raise AuthenticationError("unknown-ch", id_ch)
        if len(self.records) >= self.max_records:
            raise ResourceError("bs-key-pool-exhausted")    # F3: legit nodes now locked out
        k_sc = random_bytes(KEY_LEN)
        self.records.append((id_sn, id_ch, k_sc))
        self.work_done += 1
        return {
            "type": "O3",
            "id_sn": id_sn,
            "for_ch": ctr_encrypt(k_ch, k_sc),
            "blob": ctr_encrypt(k_sn, k_sc + id_ch.encode()),
        }


@dataclass
class OldClusterHead:
    id: str
    k: bytes
    member_keys: dict[str, bytes] = field(default_factory=dict)   # ID_SN -> K_SC

    def on_o1(self, o1: dict) -> dict:
        # F2: the CH does not add any proof of its own identity
        return {"type": "O2", "id_ch": self.id, "id_sn": fld(o1, "id_sn", str), "a_sn": fld(o1, "a_sn", bytes)}

    def on_o3(self, o3: dict) -> dict:
        id_sn = fld(o3, "id_sn", str)
        self.member_keys[id_sn] = ctr_decrypt(self.k, fld(o3, "for_ch", bytes))
        return {"type": "O4", "id_ch": self.id, "blob": fld(o3, "blob", bytes)}

    def open_data(self, frame: dict) -> bytes:
        id_sn = fld(frame, "id_sn", str)
        k_sc = self.member_keys.get(id_sn)
        if k_sc is None:
            raise StateError("not-joined", id_sn)
        return ctr_decrypt(k_sc, fld(frame, "ct", bytes))   # F6: nothing detects tampering


@dataclass
class OldSensorNode:
    id: str
    k: bytes
    k_sc: bytes | None = None
    ch_id: str | None = None

    def start_join(self) -> dict:
        return {"type": "O1", "id_sn": self.id, "a_sn": H(self.id, self.k)}   # F1: identical every time

    def on_o4(self, o4: dict) -> None:
        plain = ctr_decrypt(self.k, fld(o4, "blob", bytes))
        # F4: no check that this answers *our* request, or that it is recent
        self.k_sc, self.ch_id = plain[:KEY_LEN], plain[KEY_LEN:].decode(errors="replace")

    def seal_data(self, reading: bytes) -> dict:
        if self.k_sc is None:
            raise StateError("not-joined")
        return {"type": "DATA", "id_sn": self.id, "ct": ctr_encrypt(self.k_sc, reading)}


def provision_old_network(sn_ids=("SN-1",), ch_ids=("CH-1",), max_records: int = 64):
    """Factory pre-deployment: create every key and hand them out."""
    keys = {i: random_bytes(KEY_LEN) for i in (*sn_ids, *ch_ids)}
    bs = OldBaseStation(node_keys=dict(keys), max_records=max_records)
    chs = {i: OldClusterHead(i, keys[i]) for i in ch_ids}
    sns = {i: OldSensorNode(i, keys[i]) for i in sn_ids}
    return bs, chs, sns
