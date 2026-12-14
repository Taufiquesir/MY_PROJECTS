"""Edge cases from the beginner notes (part 6) that had no test of their own."""
import pytest

from ehcpabe import (AccessDenied, AccessTree, PolicyError, decrypt, encrypt, extend_internal_graft,
                     keygen)

from .conftest import FILES, HOSPITAL


def test_same_attribute_in_two_leaves(keys):
    """#10: one key component is used for both leaves."""
    pk, msk = keys
    ct, _ = encrypt(pk, "@x((a and b) or (a and c))", {"x": b"ok"})
    assert decrypt(keygen(pk, msk, ["a", "c"]), ct) == {"x": b"ok"}
    assert decrypt(keygen(pk, msk, ["a", "b"]), ct) == {"x": b"ok"}
    with pytest.raises(AccessDenied):
        decrypt(keygen(pk, msk, ["b", "c"]), ct)          # no 'a'


def test_duplicate_and_mixed_case_attributes_in_keygen(keys):
    """#14 and #5: a key request is a set, and names are case-insensitive."""
    pk, msk = keys
    sk = keygen(pk, msk, ["Doctor", "doctor", " DOCTOR ", "cardiology"])
    assert sk.attrs == {"doctor", "cardiology"}


@pytest.mark.parametrize("bad", ["bad name", "a&b", "", "and", "or", "of", "x" * 0 + "!"])
def test_keygen_rejects_bad_attribute_names(keys, bad):
    """#6 and #7: reserved words and illegal characters cannot be attributes."""
    pk, msk = keys
    with pytest.raises(PolicyError):
        keygen(pk, msk, [bad])


@pytest.mark.parametrize("bad", ["of", "a and of", "or or", "and"])
def test_reserved_words_cannot_be_attributes_in_policies(bad):
    with pytest.raises(PolicyError):
        AccessTree.parse(bad)


def test_huge_policy_is_refused():
    """#11: more than 4096 nodes is refused (guard against huge input)."""
    with pytest.raises(PolicyError, match="too large"):
        AccessTree.parse(" or ".join(f"a{i}" for i in range(5000)))
    assert len(AccessTree.parse(" or ".join(f"a{i}" for i in range(500))).leaves()) == 500


def test_non_bytes_file_is_refused(keys):
    pk, _ = keys
    with pytest.raises(TypeError):
        encrypt(pk, "@a(x)", {"a": "this is a str, not bytes"})


def test_bad_label_spelling_is_refused(keys):
    pk, _ = keys
    for bad in ("@a b(x)", "@(x)", "@a$(x)"):
        with pytest.raises(PolicyError):
            encrypt(pk, bad, {"a": b"1"})


def test_choice_among_satisfied_children_is_stable(keys):
    """#26: when several children satisfy a gate, any choice gives the same plaintext."""
    pk, msk = keys
    ct, _ = encrypt(pk, "@l(2 of (a, b, c, d))", {"l": b"same"})
    for attrs in (["a", "b"], ["c", "d"], ["a", "b", "c", "d"], ["b", "d", "a"]):
        assert decrypt(keygen(pk, msk, attrs), ct) == {"l": b"same"}


def test_old_copy_keeps_old_access_after_tightening(hospital):
    """#46: tightening a gate does not remove access from someone holding the OLD package."""
    pk, msk, ct, st = hospital
    gate = ct.tree.transport_nodes()["report"]
    ct_new, _, _ = extend_internal_graft(pk, ct, st, gate.id, "hipaa_trained", tighten=True)
    user = keygen(pk, msk, ["doctor", "cardiology"])
    assert set(decrypt(user, ct)) == {"summary", "report"}          # old copy: still readable
    assert set(decrypt(user, ct_new)) == {"summary"}                 # new copy: report now locked


def test_user_with_no_attributes_and_unknown_level(hospital):
    """#13 and #24."""
    pk, msk, ct, _ = hospital
    nobody = keygen(pk, msk, [])
    with pytest.raises(AccessDenied):
        decrypt(nobody, ct)
    with pytest.raises(KeyError):
        decrypt(nobody, ct, ["no-such-level"])


def test_decrypt_does_not_change_the_ciphertext(hospital):
    """Opening is read-only: the package is identical before and after."""
    import json
    pk, msk, ct, _ = hospital
    before = json.dumps(ct.to_dict(), sort_keys=True)
    decrypt(keygen(pk, msk, ["doctor", "cardiology", "senior"]), ct)
    assert json.dumps(ct.to_dict(), sort_keys=True) == before
    assert decrypt(keygen(pk, msk, ["nurse"]), ct) == {"summary": FILES["summary"]}
