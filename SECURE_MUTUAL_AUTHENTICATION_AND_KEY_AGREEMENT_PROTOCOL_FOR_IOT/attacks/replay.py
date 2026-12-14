"""Replay attack: record a valid login message, send it again later.

Old scheme : A_SN = H(ID_SN || K_SN) never changes, so a recorded O1 is
             accepted forever -> the BS hands out a new key to the attacker's copy.
Enhanced   : M1/M2 carry a timestamp AND are remembered in a replay cache,
             M4 is bound to the SN's fresh T1 and R_SN.
"""
import sys
from attacks.common import BLOCKED, SUCCESS, AttackResult, main, try_step  # noqa: I001  (sets sys.path)

from iotauth.common.clock import ManualClock
from iotauth.enhanced_scheme import provision_enhanced_network
from iotauth.old_scheme import provision_old_network
from iotauth.runner import enhanced_handshake, old_handshake, record


def attack_old() -> AttackResult:
    res = AttackResult("Replay of a recorded login (O1)", "old", BLOCKED)
    bs, chs, sns = provision_old_network()
    ch, sn = chs["CH-1"], sns["SN-1"]
    log: list = []
    old_handshake(bs, ch, sn, record(log))
    o1 = dict(log[0][1])
    res.log("eavesdropped one genuine join of SN-1 (O1)")
    before = bs.work_done
    if try_step(res, "one hour later, attacker replays O1 to CH-1", lambda: bs.on_o2(ch.on_o1(o1))):
        res.outcome = SUCCESS
        res.log(f"BS generated and distributed a new key for the replay (key generations {before} -> {bs.work_done})")
    return res


def attack_enhanced() -> AttackResult:
    res = AttackResult("Replay of a recorded login (O1)", "enhanced", BLOCKED)
    clock = ManualClock()
    bs, chs, sns = provision_enhanced_network(clock=clock)
    ch, sn = chs["CH-1"], sns["SN-1"]
    log: list = []
    enhanced_handshake(bs, ch, sn, record(log))
    m = {lbl.split()[0]: msg for lbl, msg in log}
    res.log("eavesdropped one genuine handshake of SN-1 (M1..M5)")
    accepted = []
    clock.advance(50)   # still inside the 2 s window: the timestamp alone would pass
    accepted.append(try_step(res, "replay M1 to CH within the window", lambda: ch.on_m1(m["M1"])))
    accepted.append(try_step(res, "replay M2 directly to BS within the window", lambda: bs.on_m2(m["M2"])))
    clock.advance(60_000)
    accepted.append(try_step(res, "replay M1 one minute later", lambda: ch.on_m1(m["M1"])))
    accepted.append(try_step(res, "replay M2 one minute later", lambda: bs.on_m2(m["M2"])))
    sn.start_auth("CH-1")
    m4 = dict(m["M4"], t3=clock.now_ms(), t4=clock.now_ms())   # even with refreshed timestamps
    accepted.append(try_step(res, "replay old M4 to SN (timestamps refreshed)", lambda: sn.on_m4(m4)))
    if any(accepted):
        res.outcome = SUCCESS
    return res


if __name__ == "__main__":
    main(sys.modules[__name__])
