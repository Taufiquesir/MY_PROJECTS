"""Man-in-the-middle: sit between two honest nodes and modify messages.

Old scheme : data is AES-CTR without a MAC. Flipping ciphertext bits flips the
             same plaintext bits: the attacker turns "temp=25" into "temp=95"
             without knowing the key, and the CH cannot notice.
Enhanced   : (a) AES-GCM detects any change of a data frame;
             (b) swapping in the attacker's own ECDH point (the classic
                 unauthenticated-Diffie-Hellman MITM) breaks mac1 / auth_SN.
"""
import sys

from attacks.common import BLOCKED, SUCCESS, AttackResult, main, try_step  # noqa: I001

from iotauth.common.clock import ManualClock
from iotauth.common.crypto import ECKeyPair
from iotauth.enhanced_scheme import provision_enhanced_network
from iotauth.old_scheme import provision_old_network
from iotauth.runner import enhanced_handshake, old_handshake


def _flip(ct: bytes, offset: int, old: bytes, new: bytes) -> bytes:
    """XOR (old XOR new) into the ciphertext at ``offset`` (CTR malleability)."""
    b = bytearray(ct)
    for i, (x, y) in enumerate(zip(old, new)):
        b[offset + i] ^= x ^ y
    return bytes(b)


def attack_old() -> AttackResult:
    res = AttackResult("MITM (tamper data / swap keys)", "old", BLOCKED)
    bs, chs, sns = provision_old_network()
    ch, sn = chs["CH-1"], sns["SN-1"]
    old_handshake(bs, ch, sn)
    frame = sn.seal_data(b"temp=25")
    frame["ct"] = _flip(frame["ct"], 16 + 5, b"25", b"95")   # 16-byte IV, then "temp=" is 5 bytes
    out = {}
    if try_step(res, 'SN sends "temp=25", attacker flips 2 ciphertext bytes', lambda: out.update(p=ch.open_data(frame))):
        res.log(f"CH received {out['p']!r} and has no way to notice")
        if out["p"] == b"temp=95":
            res.outcome = SUCCESS
    return res


def attack_enhanced() -> AttackResult:
    res = AttackResult("MITM (tamper data / swap keys)", "enhanced", BLOCKED)
    clock = ManualClock()
    bs, chs, sns = provision_enhanced_network(clock=clock)
    ch, sn = chs["CH-1"], sns["SN-1"]
    enhanced_handshake(bs, ch, sn)
    accepted = []
    frame = sn.seal_data(b"temp=25")
    ct = bytearray(frame["ct"])
    ct[12 + 5] ^= ord("2") ^ ord("9")
    ct[12 + 6] ^= ord("5") ^ ord("5")
    accepted.append(try_step(res, "flip ciphertext bits of a GCM data frame",
                             lambda: ch.open_data(dict(frame, ct=bytes(ct)))))
    evil = ECKeyPair.generate()

    def swap_r_sn(label, msg):
        if label.startswith("M1"):
            msg["r_sn"] = evil.public_bytes
        return msg

    def swap_r_ch(label, msg):
        if label.startswith("M4"):
            msg["r_ch"] = evil.public_bytes
        return msg

    accepted.append(try_step(res, "replace R_SN in M1 with attacker's point",
                             lambda: enhanced_handshake(bs, ch, sn, swap_r_sn)))
    accepted.append(try_step(res, "replace R_CH in M4 with attacker's point",
                             lambda: enhanced_handshake(bs, ch, sn, swap_r_ch)))
    if any(accepted):
        res.outcome = SUCCESS
    return res


if __name__ == "__main__":
    main(sys.modules[__name__])
