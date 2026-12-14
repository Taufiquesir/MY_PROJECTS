"""Denial of service: make the base station waste work and resources on
fake requests until genuine nodes are locked out.

Old scheme : the BS spends a key-pool slot (and a key generation + two
             encryptions) on every request that carries a valid static token.
             Replaying ONE recorded O1 a few dozen times exhausts the pool; a
             new, genuine sensor can no longer join.
Enhanced   : cheap checks first (timestamp, replay cache, HMAC). Replayed and
             forged requests are rejected before any ECC work or state
             allocation; genuine nodes keep joining.

Limitation (honest): no protocol stops a pure radio jammer or a link flood;
the goal is that each fake message costs the defender as little as possible.
"""
import os
import sys
import time

from attacks.common import BLOCKED, SUCCESS, AttackResult, main, try_step  # noqa: I001

from iotauth.common.clock import ManualClock
from iotauth.common.errors import ProtocolError
from iotauth.enhanced_scheme import provision_enhanced_network
from iotauth.old_scheme import provision_old_network
from iotauth.runner import enhanced_handshake, old_handshake, record

FLOOD = 1_000


def attack_old() -> AttackResult:
    res = AttackResult("DoS (flood BS with replayed/forged joins)", "old", BLOCKED)
    bs, chs, sns = provision_old_network(sn_ids=("SN-1", "SN-NEW"), max_records=64)
    ch = chs["CH-1"]
    log: list = []
    old_handshake(bs, ch, sns["SN-1"], record(log))
    o2 = log[1][1]
    served, t0 = 0, time.perf_counter()
    for _ in range(FLOOD):
        try:
            bs.on_o2(dict(o2))
            served += 1
        except ProtocolError:
            pass
    dt = time.perf_counter() - t0
    res.log(f"replayed one recorded O2 {FLOOD}x: BS did {served} key generations ({dt / FLOOD * 1e6:.1f} us/request)")
    if not try_step(res, "genuine new node SN-NEW tries to join", lambda: old_handshake(bs, ch, sns["SN-NEW"])):
        res.outcome = SUCCESS
        res.log("legitimate node locked out: key pool exhausted by attacker traffic")
    return res


def attack_enhanced() -> AttackResult:
    res = AttackResult("DoS (flood BS with replayed/forged joins)", "enhanced", BLOCKED)
    clock = ManualClock()
    bs, chs, sns = provision_enhanced_network(sn_ids=("SN-1", "SN-NEW"), clock=clock)
    ch = chs["CH-1"]
    log: list = []
    enhanced_handshake(bs, ch, sns["SN-1"], record(log))
    m2 = log[1][1]
    ecc_before = bs.stats.ecc_ops
    clock.advance(10)
    rejected, t0 = 0, time.perf_counter()
    for i in range(FLOOD):
        msg = dict(m2) if i % 2 == 0 else dict(m2, t2=clock.now_ms(), mac2=os.urandom(32))
        try:
            bs.on_m2(msg)
        except ProtocolError:
            rejected += 1
    dt = time.perf_counter() - t0
    res.log(f"{FLOOD} replayed + forged M2: {rejected} rejected ({dt / FLOOD * 1e6:.1f} us/request), "
            f"ECC operations caused by the flood: {bs.stats.ecc_ops - ecc_before}, replay-cache entries: {len(bs.replay)}")
    if rejected != FLOOD or bs.stats.ecc_ops != ecc_before:
        res.outcome = SUCCESS
    if not try_step(res, "genuine new node SN-NEW tries to join", lambda: enhanced_handshake(bs, ch, sns["SN-NEW"])):
        res.outcome = SUCCESS
    return res


if __name__ == "__main__":
    main(sys.modules[__name__])
