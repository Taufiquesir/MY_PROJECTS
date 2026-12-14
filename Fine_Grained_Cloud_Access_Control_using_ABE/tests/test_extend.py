"""Phase 3: extendable policy (external and internal extension)."""
import pytest

from ehcpabe import (AccessDenied, ExtensionError, accessible_levels, decrypt, diff_ciphertexts,
                     encrypt, extend_external, extend_internal_attach, extend_internal_graft,
                     keygen)

from .conftest import FILES, HOSPITAL

ALL_OLD = ["leaf:n0", "leaf:n1", "leaf:n3", "leaf:n5",
           "level:full:body", "level:full:header", "level:report:body", "level:report:header",
           "level:summary:body", "level:summary:header"]


# -------------------------------------------------------------------------------------- external
def test_external_extension_leaves_old_ciphertext_untouched(hospital):
    pk, msk, ct, st = hospital
    ct2, st2, rep = extend_external(pk, ct, st, "board_member", "audit", b"AUDIT LOG")
    d = diff_ciphertexts(ct, ct2)
    assert d["changed"] == [] and d["removed"] == []
    assert d["unchanged"] == ALL_OLD
    assert set(d["added"]) == {"leaf:n7", "level:audit:header", "level:audit:body"}
    assert rep.added_leaves == 1 and rep.new_levels == ["audit"]

    # the new level needs everything the old top needed AND the new attribute
    top = keygen(pk, msk, ["doctor", "cardiology", "senior"])
    board = keygen(pk, msk, ["doctor", "cardiology", "senior", "board_member"])
    only_board = keygen(pk, msk, ["board_member"])
    assert decrypt(top, ct2) == FILES                               # old users: unchanged
    assert decrypt(board, ct2) == {**FILES, "audit": b"AUDIT LOG"}
    with pytest.raises(AccessDenied):
        decrypt(only_board, ct2)
    # the original ciphertext object was not modified
    assert "audit" not in ct.levels and ct.tree.root.label == "full"


def test_external_extension_can_be_repeated(hospital):
    pk, msk, ct, st = hospital
    ct2, st2, _ = extend_external(pk, ct, st, "board_member", "audit", b"A")
    ct3, st3, _ = extend_external(pk, ct2, st2, "ceo or cfo", "board_minutes", b"B")
    sk = keygen(pk, msk, ["nurse", "cardiology", "senior", "board_member", "cfo"])
    assert decrypt(sk, ct3) == {**FILES, "audit": b"A", "board_minutes": b"B"}
    assert diff_ciphertexts(ct2, ct3)["changed"] == []


def test_external_or_is_refused_and_would_really_leak(hospital):
    """Security edge case: OR(old_root, X) would hand the old top level to X-holders."""
    pk, msk, ct, st = hospital
    leak_ct, _, _ = extend_external(pk, ct, st, "intern", "public", b"P", _allow_insecure_or=True)
    intern = keygen(pk, msk, ["intern"])
    leaked = decrypt(intern, leak_ct)
    assert leaked["full"] == FILES["full"]          # the leak is REAL, which is why AND is enforced
    # the public API always builds an AND root
    ct2, _, _ = extend_external(pk, ct, st, "intern", "public2", b"P")
    assert ct2.tree.root.threshold == 2 == len(ct2.tree.root.children)
    with pytest.raises(AccessDenied):
        decrypt(intern, ct2)


# ------------------------------------------------------------------------------- internal attach
def test_internal_attach_existing_node(keys):
    pk, msk = keys
    ct, st = encrypt(pk, "@full((doctor or nurse) and cardiology and senior)", {"full": b"F"})
    or_node = ct.tree.root.children[0]                    # the (doctor or nurse) gate
    ct2, st2, _ = extend_internal_attach(pk, ct, st, or_node.id, "staff_notice", b"NOTICE")
    d = diff_ciphertexts(ct, ct2)
    assert d["changed"] == [] and d["added"] == ["level:staff_notice:body",
                                                 "level:staff_notice:header"]
    assert decrypt(keygen(pk, msk, ["nurse"]), ct2) == {"staff_notice": b"NOTICE"}
    assert decrypt(keygen(pk, msk, ["nurse", "cardiology", "senior"]), ct2) == \
        {"full": b"F", "staff_notice": b"NOTICE"}


def test_internal_attach_errors(hospital):
    pk, _, ct, st = hospital
    with pytest.raises(ExtensionError):
        extend_internal_attach(pk, ct, st, ct.tree.root.id, "again", b"x")   # already a level
    with pytest.raises(ExtensionError):
        extend_internal_attach(pk, ct, st, "n999", "x", b"x")                # no such node
    with pytest.raises(ExtensionError):
        extend_internal_attach(pk, ct, st, "n0", "summary", b"x")            # label taken


def test_internal_attach_on_a_leaf(hospital):
    pk, msk, ct, st = hospital
    ct2, _, _ = extend_internal_attach(pk, ct, st, "n5", "seniors_only", b"S")  # leaf 'senior'
    assert decrypt(keygen(pk, msk, ["senior"]), ct2) == {"seniors_only": b"S"}


# --------------------------------------------------------------------------- internal graft
def test_graft_without_update_broadens(hospital):
    pk, msk, ct, st = hospital
    or_gate = ct.tree.transport_nodes()["summary"]        # (doctor or nurse)
    ct2, _, rep = extend_internal_graft(pk, ct, st, or_gate.id, "pharmacist")
    d = diff_ciphertexts(ct, ct2)
    assert d["changed"] == [] and d["unchanged"] == ALL_OLD and len(d["added"]) == 1
    assert "BROADENED" in rep.note
    assert decrypt(keygen(pk, msk, ["pharmacist"]), ct2) == {"summary": FILES["summary"]}
    with pytest.raises(AccessDenied):
        decrypt(keygen(pk, msk, ["pharmacist"]), ct)        # old version: no access


def test_graft_new_level_in_new_branch(hospital):
    pk, msk, ct, st = hospital
    report_gate = ct.tree.transport_nodes()["report"]      # 2-of-2 -> 2-of-3 (broadens report)
    ct2, _, rep = extend_internal_graft(pk, ct, st, report_gate.id, "radiology and imaging_tech",
                                        label="scan", data=b"MRI", allow_derived_access=True)
    assert rep.new_levels == ["scan"] and diff_ciphertexts(ct, ct2)["changed"] == []
    sk = keygen(pk, msk, ["radiology", "imaging_tech"])
    assert decrypt(sk, ct2) == {"scan": b"MRI"}
    # a radiology tech who is also in cardiology now satisfies 2-of-3 on the report gate
    sk2 = keygen(pk, msk, ["radiology", "imaging_tech", "cardiology"])
    assert set(decrypt(sk2, ct2)) == {"scan", "report", "summary"}


def test_graft_that_creates_derived_access_is_refused_by_default(hospital):
    pk, _, ct, st = hospital
    report_gate = ct.tree.transport_nodes()["report"]   # 2-of-2 -> 2-of-3 puts @summary under it
    with pytest.raises(ExtensionError, match="derive"):
        extend_internal_graft(pk, ct, st, report_gate.id, "radiology")
    on_leaf_under_or = ct.tree.transport_nodes()["summary"].children[1]    # the 'nurse' leaf
    with pytest.raises(ExtensionError, match="derive"):
        extend_internal_attach(pk, ct, st, on_leaf_under_or.id, "nurse_notice", b"x")


def test_sealed_owner_state_roundtrip_and_tamper(hospital):
    """Like the paper's C_sigma: the owner state can live in the cloud, encrypted."""
    import os
    from ehcpabe import IntegrityError, OwnerState
    pk, msk, ct, st = hospital
    key = os.urandom(32)
    blob = st.seal(key)
    assert b"deks" not in blob and len(blob) > 100
    st2 = OwnerState.unseal(key, blob, ct.ct_id)
    ct2, _, _ = extend_external(pk, ct, st2, "board_member", "audit", b"A")   # usable
    assert "audit" in ct2.levels
    with pytest.raises(IntegrityError):
        OwnerState.unseal(os.urandom(32), blob, ct.ct_id)                      # wrong key
    with pytest.raises(IntegrityError):
        OwnerState.unseal(key, blob, b"\x00" * 16)                             # wrong ciphertext
    bad = bytearray(blob); bad[-1] ^= 1
    with pytest.raises(IntegrityError):
        OwnerState.unseal(key, bytes(bad), ct.ct_id)


def test_graft_tighten_is_a_minor_update(hospital):
    pk, msk, ct, st = hospital
    report_gate = ct.tree.transport_nodes()["report"]
    ct2, st2, rep = extend_internal_graft(pk, ct, st, report_gate.id, "hipaa_trained",
                                          tighten=True)
    d = diff_ciphertexts(ct, ct2)
    # nothing above the gate changes; file bodies never change
    assert {"level:full:header", "leaf:n5", "level:report:header"} <= set(d["unchanged"])
    assert all(k in d["unchanged"] for k in d["unchanged"] if k.endswith(":body"))
    assert not any(k.endswith(":body") for k in d["changed"])
    # leaves under the gate and the level inside it (summary) were refreshed
    assert set(d["changed"]) == {"leaf:n0", "leaf:n1", "leaf:n3", "level:summary:header"}
    assert rep.refreshed_leaves == 3 and rep.rewrapped_levels == ["summary"]

    old_report_user = keygen(pk, msk, ["doctor", "cardiology"])
    assert set(decrypt(old_report_user, ct2)) == {"summary"}       # report now needs hipaa
    new_user = keygen(pk, msk, ["doctor", "cardiology", "hipaa_trained", "senior"])
    assert decrypt(new_user, ct2) == FILES
    # extension state stays usable for further extension
    ct3, _, _ = extend_external(pk, ct2, st2, "board_member", "audit", b"A")
    assert decrypt(keygen(pk, msk, ["doctor", "cardiology", "hipaa_trained", "senior",
                                    "board_member"]), ct3)["audit"] == b"A"


def test_graft_errors(hospital):
    pk, _, ct, st = hospital
    with pytest.raises(ExtensionError):
        extend_internal_graft(pk, ct, st, "n0", "x")                      # under a leaf
    with pytest.raises(ExtensionError):
        extend_internal_graft(pk, ct, st, ct.tree.root.id, "x", label="l")  # label w/o data
    with pytest.raises(ExtensionError):
        extend_internal_graft(pk, ct, st, ct.tree.root.id, "@sneaky(x)")  # labels in sub-policy


def test_state_mismatch_is_refused(keys, hospital):
    pk, _, ct, _ = hospital
    _, other_state = encrypt(pk, HOSPITAL, FILES)
    with pytest.raises(ExtensionError):
        extend_external(pk, ct, other_state, "x", "new", b"x")


def test_extension_matches_symbolic_oracle(hospital):
    pk, msk, ct, st = hospital
    ct2, st2, _ = extend_external(pk, ct, st, "board_member", "audit", b"A")
    ct3, st3, _ = extend_internal_graft(pk, ct2, st2, ct2.tree.transport_nodes()["summary"].id,
                                        "pharmacist")
    for attrs in (["pharmacist", "cardiology"], ["pharmacist", "cardiology", "senior",
                                                  "board_member"], ["board_member"]):
        exp = accessible_levels(ct3.tree, set(attrs))
        sk = keygen(pk, msk, attrs)
        if exp:
            assert set(decrypt(sk, ct3)) == exp
        else:
            with pytest.raises(AccessDenied):
                decrypt(sk, ct3)
