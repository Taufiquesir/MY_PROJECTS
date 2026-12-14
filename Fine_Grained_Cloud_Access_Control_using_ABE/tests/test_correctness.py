"""Phase 2/4: correctness. Every authorised user decrypts exactly the levels they are allowed."""
import json
import random

import pytest

from baseline import cpabe_bsw07 as bsw
from ehcpabe import (AccessDenied, AccessTree, Ciphertext, OwnerState, PolicyError, PublicKey,
                     SecretKey, accessible_levels, decrypt, encrypt, keygen)
from ehcpabe.pairing import get_group
from ehcpabe.sss import eval_poly, interpolate_coeffs, lagrange_coeffs, poly_with_constraints

from .conftest import FILES, HOSPITAL

R = get_group().order


# ---------------------------------------------------------------------------------- policy parser
@pytest.mark.parametrize("text,expected", [
    ("a", "a"),
    ("a and b", "a and b"),
    ("a or b and c", "a or (b and c)"),                       # AND binds tighter than OR
    ("(a or b) and c", "(a or b) and c"),
    ("2 of (a, b, c)", "2 of (a, b, c)"),
    ("Doctor AND Cardiology", "doctor and cardiology"),      # case-insensitive
    ("dept:cardio and clearance=3", "dept:cardio and clearance=3"),
    ("@x(a)", "@x(a)"),
    ("1 of (a, b)", "a or b"),
    ("2 of (a, b)", "a and b"),
])
def test_parser_roundtrip(text, expected):
    t = AccessTree.parse(text)
    assert t.to_string() == expected
    assert AccessTree.parse(t.to_string()).to_string() == expected   # printing is stable


@pytest.mark.parametrize("bad", [
    "", "   ", "a and", "or a", "(a", "a)", "a b", "4 of (a, b, c)", "0 of (a, b)",
    "a and and b", "@x(@y(a))", "@x(a) and @x(b)", "a, b", "a & b", "and", "@(a)",
])
def test_parser_rejects(bad):
    with pytest.raises(PolicyError):
        AccessTree.parse(bad)


def test_tree_serialisation_roundtrip():
    t = AccessTree.parse(HOSPITAL)
    t2 = AccessTree.from_dict(json.loads(json.dumps(t.to_dict())))
    assert t2.to_string() == t.to_string() and t2.next_id == t.next_id


# ------------------------------------------------------------------------------- secret sharing
def test_shamir_threshold_property():
    for t in range(1, 6):
        secret = random.randrange(R)
        q = poly_with_constraints({0: secret}, t - 1, R)
        shares = [(i, eval_poly(q, i, R)) for i in range(1, 8)]
        pts = random.sample(shares, t)
        lc = lagrange_coeffs([x for x, _ in pts], 0, R)
        assert sum(y * c for (_, y), c in zip(pts, lc)) % R == secret


def test_interpolate_coeffs_matches_eval():
    pts = [(0, 5), (1, 7), (9, 123456789)]
    q = interpolate_coeffs(pts, R)
    assert all(eval_poly(q, x, R) == y for x, y in pts)


def test_lagrange_rejects_duplicate_points():
    with pytest.raises(ValueError):
        lagrange_coeffs([1, 1], 0, R)


# --------------------------------------------------------------------------- hierarchy semantics
@pytest.mark.parametrize("attrs,levels", [
    ([], set()),
    (["doctor"], {"summary"}),
    (["nurse"], {"summary"}),
    (["cardiology"], set()),
    (["senior"], set()),
    (["doctor", "cardiology"], {"summary", "report"}),
    (["nurse", "senior"], {"summary"}),
    (["cardiology", "senior"], set()),
    (["doctor", "cardiology", "senior"], {"summary", "report", "full"}),
    (["Doctor", "NURSE", "cardiology", "senior", "extra"], {"summary", "report", "full"}),
])
def test_hospital_levels(hospital, attrs, levels):
    pk, msk, ct, _ = hospital
    sk = keygen(pk, msk, attrs)
    assert accessible_levels(ct.tree, set(attrs)) == levels
    if not levels:
        with pytest.raises(AccessDenied):
            decrypt(sk, ct)
        return
    out = decrypt(sk, ct)
    assert set(out) == levels
    assert all(out[l] == FILES[l] for l in levels)


def test_request_specific_level(hospital):
    pk, msk, ct, _ = hospital
    sk = keygen(pk, msk, ["doctor", "cardiology"])
    assert decrypt(sk, ct, ["summary"]) == {"summary": FILES["summary"]}
    with pytest.raises(AccessDenied):
        decrypt(sk, ct, ["full"])
    with pytest.raises(KeyError):
        decrypt(sk, ct, ["no-such-level"])


def test_single_leaf_policy_and_empty_file(keys):
    pk, msk = keys
    ct, _ = encrypt(pk, "@only(admin)", {"only": b""})
    assert decrypt(keygen(pk, msk, ["admin"]), ct) == {"only": b""}


def test_named_files_and_large_body(keys):
    pk, msk = keys
    big = bytes(range(256)) * 4096         # 1 MiB
    ct, _ = encrypt(pk, "@a(x and y)", {"a": ("scan.dcm", big)})
    assert ct.levels["a"].name == "scan.dcm"
    assert decrypt(keygen(pk, msk, ["x", "y"]), ct)["a"] == big


def test_files_must_match_labels(keys):
    pk, _ = keys
    with pytest.raises(PolicyError):
        encrypt(pk, "@a(x) and @b(y)", {"a": b"1"})
    with pytest.raises(PolicyError):
        encrypt(pk, "@a(x)", {"a": b"1", "zzz": b"2"})
    with pytest.raises(PolicyError):
        encrypt(pk, "x and y", {})


def test_threshold_gates(keys):
    pk, msk = keys
    ct, _ = encrypt(pk, "@lvl(2 of (a, b, c))", {"lvl": b"ok"})
    for attrs, ok in [(["a"], False), (["a", "b"], True), (["a", "c"], True),
                      (["b", "c"], True), (["a", "b", "c"], True), (["c"], False)]:
        sk = keygen(pk, msk, attrs)
        if ok:
            assert decrypt(sk, ct) == {"lvl": b"ok"}
        else:
            with pytest.raises(AccessDenied):
                decrypt(sk, ct)


def test_downward_derivation_through_threshold_gate(keys):
    """Hierarchy property: satisfying a higher level gives the lower level BELOW it, even when
    the lower level's own sub-policy is not satisfied (the gate's polynomial is fully known)."""
    pk, msk = keys
    ct, _ = encrypt(pk, "@top(2 of (@low(x and y), a, b))", {"top": b"T", "low": b"L"},
                    allow_derived_access=True)
    sk = keygen(pk, msk, ["a", "b"])          # satisfies top via a, b; NOT x and y
    assert accessible_levels(ct.tree, {"a", "b"}) == {"top", "low"}
    assert decrypt(sk, ct) == {"top": b"T", "low": b"L"}


def test_derived_access_is_refused_by_default(keys):
    """A level under a non-AND gate would be readable by users outside its own policy."""
    pk, msk = keys
    from ehcpabe import derived_access_risks
    for bad in ("@top(2 of (@low(x and y), a, b))", "@top(@a(x) or y)", "@t(@a(x) or y) and z"):
        if "@t(" in bad:
            bad = "@t( 2 of (@a(x), y, z) )"
        with pytest.raises(PolicyError, match="derive"):
            encrypt(pk, bad, {l: b"." for l in AccessTree.parse(bad).transport_nodes()})
        assert derived_access_risks(AccessTree.parse(bad))
    # the demo hierarchy and plain AND chains are clean
    assert derived_access_risks(AccessTree.parse(HOSPITAL)) == []
    # and the wider access is real: under @top(@a(x) or y) a user with only y reads @a
    ct, _ = encrypt(pk, "@top(@a(x) or y)", {"top": b"T", "a": b"A"}, allow_derived_access=True)
    assert decrypt(keygen(pk, msk, ["y"]), ct) == {"top": b"T", "a": b"A"}


def test_random_policies_match_symbolic_oracle(keys):
    """Property test: for random trees and random attribute sets, the crypto decrypts exactly
    the levels the symbolic planner predicts."""
    pk, msk = keys
    rng = random.Random(1234)
    universe = [f"a{i}" for i in range(6)]

    def rand_policy(depth, labels):
        if depth == 0 or rng.random() < 0.3:
            s = rng.choice(universe)
        else:
            n = rng.randint(2, 3)
            kids = [rand_policy(depth - 1, labels) for _ in range(n)]
            t = rng.randint(1, n)
            s = f"{t} of ({', '.join(kids)})"
        if rng.random() < 0.35:
            lbl = f"l{len(labels)}"
            labels.append(lbl)
            s = f"@{lbl}({s})"
        return s

    checked = 0
    for _ in range(25):
        labels: list[str] = []
        pol = rand_policy(3, labels)
        if not labels:
            pol, labels = f"@top({pol})", ["top"]
        files = {l: f"data-{l}".encode() for l in labels}
        ct, _ = encrypt(pk, pol, files, allow_derived_access=True)   # random trees: derivation is fine
        for _ in range(4):
            attrs = set(rng.sample(universe, rng.randint(0, 5)))
            expected = accessible_levels(ct.tree, attrs)
            sk = keygen(pk, msk, attrs)
            if expected:
                assert decrypt(sk, ct) == {l: files[l] for l in expected}, pol
            else:
                with pytest.raises(AccessDenied):
                    decrypt(sk, ct)
            checked += 1
    assert checked == 100


# ------------------------------------------------------------------------------- serialisation
def test_json_roundtrip_of_everything(hospital):
    pk, msk, ct, state = hospital
    sk = keygen(pk, msk, ["doctor", "cardiology", "senior"])
    pk2 = PublicKey.from_dict(json.loads(json.dumps(pk.to_dict())))
    sk2 = SecretKey.from_dict(json.loads(json.dumps(sk.to_dict())))
    ct2 = Ciphertext.from_dict(json.loads(json.dumps(ct.to_dict())))
    st2 = OwnerState.from_dict(json.loads(json.dumps(state.to_dict())))
    assert decrypt(sk2, ct2) == FILES
    assert st2.polys == state.polys and st2.deks == state.deks
    # a ciphertext made with the reloaded PK still works
    ct3, _ = encrypt(pk2, HOSPITAL, FILES)
    assert decrypt(sk, ct3) == FILES


# ------------------------------------------------------------------------- baseline equivalence
def test_baseline_bsw07_matches_hierarchical_semantics(hospital):
    pk, msk, ct, _ = hospital
    cts = bsw.encrypt_files(pk, HOSPITAL, FILES)
    assert bsw.level_policies(HOSPITAL) == {
        "summary": "doctor or nurse",
        "report": "(doctor or nurse) and cardiology",
        "full": "((doctor or nurse) and cardiology) and senior",
    }
    for attrs in (["doctor"], ["nurse", "cardiology"], ["doctor", "cardiology", "senior"], []):
        sk = keygen(pk, msk, attrs)
        base = bsw.decrypt_files(sk, cts)
        try:
            ours = decrypt(sk, ct)
        except AccessDenied:
            ours = {}
        assert base == ours


def test_hierarchical_ciphertext_is_smaller_than_baseline(hospital):
    pk, _, ct, _ = hospital
    cts = bsw.encrypt_files(pk, HOSPITAL, FILES)
    ours = ct.size_breakdown()["abe_overhead"]
    base = sum(c.size_breakdown()["abe_overhead"] for c in cts.values())
    assert ours < base   # 4 shared leaves vs 2 + 3 + 4 = 9 separate leaves
