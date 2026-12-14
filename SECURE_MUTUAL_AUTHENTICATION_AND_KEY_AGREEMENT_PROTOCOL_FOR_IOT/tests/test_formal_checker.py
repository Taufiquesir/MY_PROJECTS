"""The Dolev-Yao checker itself must be right, or its verdicts mean nothing."""
from formal.dolev_yao.checker import Knowledge, cat, dh, h, senc
from formal.dolev_yao.models import enhanced_goals, old_goals


def test_split_and_build():
    k = Knowledge([cat("a", "b")])
    assert k.can_build("a") and k.can_build(h("a", "b"))
    assert not k.can_build("c")


def test_hash_is_one_way():
    k = Knowledge([h("secret")])
    assert not k.can_build("secret")


def test_decrypt_needs_key():
    assert not Knowledge([senc("k", "m")]).can_build("m")
    assert Knowledge([senc("k", "m"), "k"]).can_build("m")


def test_diffie_hellman():
    k = Knowledge([dh("a"), dh("b")])
    assert not k.can_build(dh("a", "b"))          # passive eavesdropper: CDH is hard
    k.add("e")
    assert k.can_build(dh("a", "e"))              # attacker with own scalar e can do ECDH with a
    assert Knowledge([]).can_build(dh())          # G is public


def test_expected_verdicts():
    old = dict(old_goals())
    assert old["Secrecy of K_SC (no compromise)"] == "SAFE"
    assert sum(v == "ATTACK FOUND" for v in old.values()) == 4
    enh = enhanced_goals()
    assert all(v == "SAFE" for g, v in enh if not g.startswith("KCI"))
    assert [v for g, v in enh if g.startswith("KCI")] == ["ATTACK FOUND"]
