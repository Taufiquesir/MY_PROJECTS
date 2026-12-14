"""No mutual authentication: can the SENSOR tell a fake cluster head from a real one?

Old scheme : SN accepts any O4 that decrypts. An attacker who blocks the real
             CH and answers a rebooted SN with an OLD recorded O4 is accepted:
             SN installs a stale key and believes it joined CH-1. SN never
             authenticated anybody.
Enhanced   : auth_SN is a MAC by the BS over SN's own fresh T1 and R_SN; an
             old M4 (or one forged by a fake CH) does not verify.
"""
import sys

from attacks.common import BLOCKED, SUCCESS, AttackResult, main, try_step  # noqa: I001

from iotauth.common.clock import ManualClock
from iotauth.enhanced_scheme import provision_enhanced_network
from iotauth.old_scheme import provision_old_network
from iotauth.runner import enhanced_handshake, old_handshake, record


def attack_old() -> AttackResult:
    res = AttackResult("Fake cluster head (no mutual auth.)", "old", BLOCKED)
    bs, chs, sns = provision_old_network()
    ch, sn = chs["CH-1"], sns["SN-1"]
    log: list = []
    old_handshake(bs, ch, sn, record(log))
    old_o4 = log[3][1]
    first_key = sn.k_sc
    old_handshake(bs, ch, sn)               # later re-join: SN now has a newer key
    res.log("SN-1 rebooted and re-joined; attacker blocks the real CH and answers with an old O4")
    sn.start_join()
    if try_step(res, "SN-1 processes the attacker's (old) O4", lambda: sn.on_o4(old_o4)):
        res.outcome = SUCCESS
        res.log(f"SN-1 believes it joined {sn.ch_id} and rolled back to a stale key: {sn.k_sc == first_key}")
    return res


def attack_enhanced() -> AttackResult:
    res = AttackResult("Fake cluster head (no mutual auth.)", "enhanced", BLOCKED)
    clock = ManualClock()
    bs, chs, sns = provision_enhanced_network(clock=clock)
    ch, sn = chs["CH-1"], sns["SN-1"]
    log: list = []
    enhanced_handshake(bs, ch, sn, record(log))
    old_m4 = log[3][1]
    clock.advance(100)
    sn.start_auth("CH-1")
    res.log("SN-1 starts a new handshake; attacker blocks the real CH and answers with the old M4")
    accepted = [try_step(res, "SN-1 processes the old M4 (inside the time window)", lambda: sn.on_m4(old_m4))]
    sn.start_auth("CH-1")
    refreshed = dict(old_m4, t3=clock.now_ms(), t4=clock.now_ms())
    accepted.append(try_step(res, "same, with timestamps rewritten to 'now'", lambda: sn.on_m4(refreshed)))
    if any(accepted):
        res.outcome = SUCCESS
    return res


if __name__ == "__main__":
    main(sys.modules[__name__])
