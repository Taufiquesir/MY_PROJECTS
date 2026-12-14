"""Impersonation: create a NEW message (not just a copy) that is accepted
as coming from a legitimate node.

Old scheme : the CH does not prove its identity in O2 and A_SN is static, so
             from one eavesdropped O1 the attacker forges a join of SN-1 into
             cluster CH-2, a message SN-1 never sent.
Enhanced   : every claim is covered by a MAC under the claimer's RS, which
             the attacker does not know; ID_CH is inside SN's mac1.
"""
import os
import sys

from attacks.common import BLOCKED, SUCCESS, AttackResult, main, try_step  # noqa: I001  (sets sys.path)

from iotauth.common.clock import ManualClock
from iotauth.common.crypto import ECKeyPair
from iotauth.enhanced_scheme import provision_enhanced_network
from iotauth.old_scheme import provision_old_network
from iotauth.runner import enhanced_handshake, old_handshake, record


def attack_old() -> AttackResult:
    res = AttackResult("Impersonation (forge SN / CH messages)", "old", BLOCKED)
    bs, chs, sns = provision_old_network(ch_ids=("CH-1", "CH-2"))
    log: list = []
    old_handshake(bs, chs["CH-1"], sns["SN-1"], record(log))
    a_sn = log[0][1]["a_sn"]
    forged = {"type": "O2", "id_ch": "CH-2", "id_sn": "SN-1", "a_sn": a_sn}
    res.log("eavesdropped SN-1 joining CH-1; forged an O2 'SN-1 joins CH-2' sent from the attacker's radio")
    if try_step(res, "BS processes forged O2 (claims to be CH-2, on behalf of SN-1)", lambda: bs.on_o2(forged)):
        res.outcome = SUCCESS
        res.log(f"BS now believes SN-1 belongs to CH-2: records {[(r[0], r[1]) for r in bs.records]}")
    return res


def attack_enhanced() -> AttackResult:
    res = AttackResult("Impersonation (forge SN / CH messages)", "enhanced", BLOCKED)
    clock = ManualClock()
    bs, chs, sns = provision_enhanced_network(ch_ids=("CH-1", "CH-2"), clock=clock)
    ch1, ch2, sn = chs["CH-1"], chs["CH-2"], sns["SN-1"]
    log: list = []
    enhanced_handshake(bs, ch1, sn, record(log))
    m = {lbl.split()[0]: msg for lbl, msg in log}
    evil = ECKeyPair.generate()
    now = clock.now_ms()
    accepted = []
    forged_m1 = {"type": "M1", "id_sn": "SN-1", "id_ch": "CH-1", "t1": now, "r_sn": evil.public_bytes,
                 "mac1": os.urandom(32)}
    accepted.append(try_step(res, "forged M1 as SN-1 (attacker's point, guessed MAC)",
                             lambda: bs.on_m2(ch1.on_m1(forged_m1))))
    genuine_m1 = sn.start_auth("CH-1")
    accepted.append(try_step(res, "genuine fresh M1 of SN-1 relayed through CH-2",
                             lambda: bs.on_m2(ch2.on_m1(dict(genuine_m1, id_ch="CH-2")))))
    forged_m2 = dict(m["M2"], t2=now, mac2=os.urandom(32))
    accepted.append(try_step(res, "forged M2 as CH-1 (guessed MAC)", lambda: bs.on_m2(forged_m2)))
    fake_m4 = {"type": "M4", "id_ch": "CH-1", "id_sn": "SN-1", "r_ch": evil.public_bytes, "t3": now,
               "auth_sn": os.urandom(32), "t4": now, "conf_ch": os.urandom(32)}
    accepted.append(try_step(res, "attacker poses as CH-1 and answers SN-1 with a forged M4",
                             lambda: sn.on_m4(fake_m4)))
    if any(accepted):
        res.outcome = SUCCESS
    return res


if __name__ == "__main__":
    main(sys.modules[__name__])
