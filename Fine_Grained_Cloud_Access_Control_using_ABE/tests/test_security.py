"""Phase 4: security behaviour. Unauthorised users, collusion, tampering (CCA intuition), and
malformed input."""
import base64
import copy
import json

import pytest

from ehcpabe import (AccessDenied, Ciphertext, IntegrityError, SecretKey, decrypt, encrypt,
                     keygen, setup)
from ehcpabe.authority import hash_attr
from ehcpabe.encrypt import share_subtree
from ehcpabe.pairing import get_group

from .conftest import FILES, HOSPITAL

TOP = ["doctor", "cardiology", "senior"]


# ------------------------------------------------------------------------------ unauthorised
@pytest.mark.parametrize("missing", TOP)
def test_missing_one_attribute_loses_top_level(hospital, missing):
    pk, msk, ct, _ = hospital
    sk = keygen(pk, msk, [a for a in TOP if a != missing])
    with pytest.raises(AccessDenied):
        decrypt(sk, ct, ["full"])


def test_ciphertext_contains_no_plaintext_and_is_randomised(hospital):
    pk, _, ct, _ = hospital
    blob = json.dumps(ct.to_dict()).encode()
    assert all(f not in blob for f in FILES.values())
    ct2, _ = encrypt(pk, HOSPITAL, FILES)
    assert ct2.to_dict()["levels"]["full"]["C"] != ct.to_dict()["levels"]["full"]["C"]


# ------------------------------------------------------------------------------------ collusion
def test_collusion_two_users_mix_components(hospital):
    """Alice {doctor}, Bob {cardiology}, Carol {senior}: none can read "report" or "full" alone.
    Pooling their key components must not help."""
    pk, msk, ct, _ = hospital
    alice, bob, carol = (keygen(pk, msk, [a]) for a in TOP)
    pooled = {**alice.comps, **bob.comps, **carol.comps}
    for base in (alice, bob, carol):                       # whichever user's D is used
        frank = SecretKey("frankenstein", base.D, pooled)
        out = None
        with pytest.raises(IntegrityError):
            out = decrypt(frank, ct, ["full"])
        with pytest.raises(IntegrityError):
            out = decrypt(frank, ct, ["report"])
        assert out is None
    # sanity: the pooled key DOES decrypt the level that one user (alice) can open alone
    frank = SecretKey("frankenstein", alice.D, pooled)
    assert decrypt(frank, ct, ["summary"]) == {"summary": FILES["summary"]}


def test_collusion_cannot_be_fixed_by_swapping_D(hospital):
    pk, msk, ct, _ = hospital
    a = keygen(pk, msk, ["doctor", "cardiology"])         # can read report
    b = keygen(pk, msk, ["senior"])
    frank = SecretKey("x", b.D, {**a.comps, **b.comps})
    with pytest.raises(IntegrityError):
        decrypt(frank, ct, ["report"])                    # even a's own level breaks with b's D


def test_key_from_another_authority(hospital):
    pk, msk, ct, _ = hospital
    pk2, msk2 = setup()
    sk_other = keygen(pk2, msk2, TOP)
    with pytest.raises(IntegrityError):
        decrypt(sk_other, ct)


# ----------------------------------------------------------------------- tampering (CCA intuition)
def _tamper(ct, fn):
    d = copy.deepcopy(ct.to_dict())
    fn(d)
    return Ciphertext.from_dict(d)


def _g1_times_2(b64s):
    g = get_group()
    p = g.g1_from_bytes(base64.b64decode(b64s))
    return base64.b64encode(g.g1_to_bytes(g.g1_add(p, p))).decode()


def _g2_times_2(b64s):
    g = get_group()
    p = g.g2_from_bytes(base64.b64decode(b64s))
    return base64.b64encode(g.g2_to_bytes(g.g2_add(p, p))).decode()


def _flip(b64s, pos=-1):
    b = bytearray(base64.b64decode(b64s))
    b[pos] ^= 0x01
    return base64.b64encode(bytes(b)).decode()


TAMPERS = {
    "leaf C_y": lambda d: d["leaves"]["n0"].__setitem__(0, _g1_times_2(d["leaves"]["n0"][0])),
    "leaf C'_y": lambda d: d["leaves"]["n3"].__setitem__(1, _g2_times_2(d["leaves"]["n3"][1])),
    "level C_i": lambda d: d["levels"]["full"].__setitem__("C", _g1_times_2(d["levels"]["full"]["C"])),
    "wrapped DEK": lambda d: d["levels"]["full"].__setitem__("wrapped_dek", _flip(d["levels"]["full"]["wrapped_dek"])),
    "nonce": lambda d: d["levels"]["full"].__setitem__("body", _flip(d["levels"]["full"]["body"], 0)),
    "body": lambda d: d["levels"]["full"].__setitem__("body", _flip(d["levels"]["full"]["body"])),
    "file name": lambda d: d["levels"]["full"].__setitem__("name", "evil.txt"),
    "ct_id": lambda d: d.__setitem__("ct_id", "00" * 16),
    "leaf attribute": lambda d: d["tree"]["root"]["children"][1].__setitem__("attr", "doctor"),
    "gate threshold": lambda d: d["tree"]["root"].__setitem__("t", 1),
}


@pytest.mark.parametrize("what", sorted(TAMPERS))
def test_tampering_is_detected(hospital, what):
    pk, msk, ct, _ = hospital
    bad = _tamper(ct, TAMPERS[what])
    # "senior" replaced by "doctor" in the tree: give the user both, so the policy is still met
    sk = keygen(pk, msk, TOP)
    with pytest.raises(IntegrityError):
        decrypt(sk, bad, ["full"])


def test_level_swap_between_ciphertexts(hospital):
    pk, msk, ct, _ = hospital
    other, _ = encrypt(pk, HOSPITAL, {"summary": b"x", "report": b"y", "full": b"OTHER"})
    d = ct.to_dict()
    d["levels"]["full"] = other.to_dict()["levels"]["full"]
    with pytest.raises(IntegrityError):
        decrypt(keygen(pk, msk, TOP), Ciphertext.from_dict(d), ["full"])


def test_level_rename_is_detected(hospital):
    pk, msk, ct, _ = hospital
    d = ct.to_dict()
    d["levels"]["summary"], d["levels"]["report"] = d["levels"]["report"], d["levels"]["summary"]
    d["levels"]["summary"]["node_id"], d["levels"]["report"]["node_id"] = "n2", "n4"
    with pytest.raises(IntegrityError):
        decrypt(keygen(pk, msk, TOP), Ciphertext.from_dict(d), ["summary"])


def test_homomorphic_rerandomisation_attack_is_caught(hospital):
    """A malicious cloud can turn an encryption under s into a VALID-looking encryption under
    s + t (the pairing part is malleable). Without the AEAD/KDF layer the user would accept a
    different key. With it, the GCM tag fails."""
    pk, msk, ct, _ = hospital
    g = get_group()
    polys = {}
    share_subtree(g, ct.tree.root, g.random_scalar(), polys)   # attacker picks t, shares it
    bad = ct.copy()
    for nid, (c, cp) in bad.leaves.items():
        node = bad.tree.node(nid)
        bad.leaves[nid] = (g.g1_add(c, g.g1_mul(g.g1(), polys[nid][0])),
                           g.g2_add(cp, g.g2_mul(hash_attr(g, node.attr), polys[nid][0])))
    for lbl, lv in bad.levels.items():
        lv.C = g.g1_add(lv.C, g.g1_mul(pk.h, polys[lv.node_id][0]))
    with pytest.raises(IntegrityError):
        decrypt(keygen(pk, msk, TOP), bad)


# ------------------------------------------------------------------------------ malformed input
def test_invalid_point_encodings_are_rejected(hospital):
    _, _, ct, _ = hospital
    d = ct.to_dict()
    d["leaves"]["n0"][0] = base64.b64encode(b"\x00" * 48).decode()
    with pytest.raises(ValueError):
        Ciphertext.from_dict(d)
    d = ct.to_dict()
    d["leaves"]["n0"][1] = _flip(d["leaves"]["n0"][1], 20)
    with pytest.raises(ValueError):
        Ciphertext.from_dict(d)


def test_structural_mismatch_rejected(hospital):
    _, _, ct, _ = hospital
    d = ct.to_dict()
    del d["leaves"]["n0"]
    with pytest.raises(IntegrityError):
        Ciphertext.from_dict(d)
    d = ct.to_dict()
    del d["levels"]["full"]
    with pytest.raises(IntegrityError):
        Ciphertext.from_dict(d)


# --------------------------------------------------------------------- pure-Python backend (slow)
@pytest.mark.slow
def test_pyecc_backend_end_to_end():
    from ehcpabe.pairing import get_group as gg
    from ehcpabe import authority, decrypt as dec, encrypt as enc
    g = gg("pyecc")
    pk, msk = authority.setup(g)
    ct, _ = enc(pk, "@a(x and y)", {"a": b"hi"}, g)
    sk = authority.keygen(pk, msk, ["x", "y"], g)
    assert dec(sk, ct, grp=g) == {"a": b"hi"}
    with pytest.raises(AccessDenied):
        dec(authority.keygen(pk, msk, ["x"], g), ct, grp=g)
