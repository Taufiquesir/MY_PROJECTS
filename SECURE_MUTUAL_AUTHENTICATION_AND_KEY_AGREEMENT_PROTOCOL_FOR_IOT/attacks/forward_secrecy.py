"""No session key agreement / forward secrecy.

The attacker records all traffic today. Months later they capture a node
(or even the base station) and read its long-term secrets. Can they decrypt
the traffic they recorded months ago?

Old scheme : K_SC travelled encrypted under the long-term K_SN. With K_SN,
             decrypt the recorded O4 -> K_SC -> decrypt every recorded reading.
Enhanced   : SK came from ECDH of two ephemeral keys that were deleted right
             after the handshake. Long-term RS_SN, d_SN, RS_CH, d_CH and even
             x_BS do not give Z = r_SN * r_CH * G. The attacker tries every
             combination they can compute; none decrypts.
"""
import sys

from attacks.common import BLOCKED, SUCCESS, AttackResult, main  # noqa: I001

from iotauth.common.clock import ManualClock
from iotauth.common.crypto import InvalidTag, aead_decrypt, ctr_decrypt
from iotauth.common.encoding import encode
from iotauth.enhanced_scheme import provision_enhanced_network
from iotauth.enhanced_scheme.session_key import derive_session_keys
from iotauth.old_scheme import provision_old_network
from iotauth.old_scheme.entities import KEY_LEN
from iotauth.runner import enhanced_handshake, old_handshake, record


def attack_old() -> AttackResult:
    res = AttackResult("Past traffic after node capture (FS)", "old", BLOCKED)
    bs, chs, sns = provision_old_network()
    ch, sn = chs["CH-1"], sns["SN-1"]
    log: list = []
    old_handshake(bs, ch, sn, record(log))
    recorded = sn.seal_data(b"secret reading 42")
    res.log("recorded the join (O4) and one encrypted reading")
    k_sn = sn.k                                     # later: node captured, flash memory dumped
    k_sc = ctr_decrypt(k_sn, log[3][1]["blob"])[:KEY_LEN]
    plain = ctr_decrypt(k_sc, recorded["ct"])
    res.log(f"captured K_SN -> decrypted O4 -> K_SC -> recorded reading = {plain!r}")
    if plain == b"secret reading 42":
        res.outcome = SUCCESS
    return res


def attack_enhanced() -> AttackResult:
    res = AttackResult("Past traffic after node capture (FS)", "enhanced", BLOCKED)
    clock = ManualClock()
    bs, chs, sns = provision_enhanced_network(clock=clock)
    ch, sn = chs["CH-1"], sns["SN-1"]
    log: list = []
    enhanced_handshake(bs, ch, sn, record(log))
    m = {lbl.split()[0]: msg for lbl, msg in log}
    frame = sn.seal_data(b"secret reading 42")
    res.log("recorded the full handshake and one encrypted reading")
    # Later: everything long-term is captured.
    secrets = {"d_SN": sn.keypair, "d_CH": ch.keypair, "x_BS": bs.master}
    res.log("captured d_SN, RS_SN, d_CH, RS_CH and even the BS master key x_BS")
    r_sn, r_ch, t1, t3 = m["M1"]["r_sn"], m["M4"]["r_ch"], m["M1"]["t1"], m["M4"]["t3"]
    aad = encode("SN-1", "CH-1", "SN->CH", frame["seq"])
    cracked = False
    for name, kp in secrets.items():
        for point_name, point in (("R_SN", r_sn), ("R_CH", r_ch)):
            z = kp.exchange(point)
            k = derive_session_keys(z, "SN-1", "CH-1", r_sn, r_ch, t1, t3)
            try:
                aead_decrypt(k.k_enc, frame["ct"], aad)
                cracked = True
                res.log(f"{name} x {point_name}: DECRYPTED")
            except InvalidTag:
                res.log(f"{name} x {point_name}: wrong key")
    res.outcome = SUCCESS if cracked else BLOCKED
    return res


if __name__ == "__main__":
    main(sys.modules[__name__])
