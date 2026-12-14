import pytest

from iotauth.common.clock import is_fresh
from iotauth.common.crypto import ECKeyPair, H, MAC, aead_decrypt, aead_encrypt, load_point, mac_ok, random_bytes
from iotauth.common.encoding import decode, encode
from iotauth.common.replay_cache import ReplayCache
from iotauth.common.wire import from_json, payload_size, to_json


def test_encoding_is_unambiguous():
    assert encode("ab", "c") != encode("a", "bc")
    assert H("ab", "c") != H("a", "bc")


def test_encoding_roundtrip_and_truncation():
    blob = encode(b"x", "yz", 7)
    assert decode(blob) == [b"x", b"yz", (7).to_bytes(8, "big")]
    with pytest.raises(ValueError):
        decode(blob[:-1])


@pytest.mark.parametrize("bad", [True, -1, 1.5, None])
def test_encoding_rejects_bad_types(bad):
    with pytest.raises((TypeError, ValueError)):
        encode(bad)


def test_mac_and_constant_time_check():
    k = random_bytes(32)
    tag = MAC(k, "m")
    assert mac_ok(k, tag, "m")
    assert not mac_ok(k, tag, "n")
    assert not mac_ok(random_bytes(32), tag, "m")


def test_aead_detects_tampering_and_wrong_aad():
    k = random_bytes(32)
    ct = aead_encrypt(k, b"hello", b"aad")
    assert aead_decrypt(k, ct, b"aad") == b"hello"
    bad = bytearray(ct)
    bad[-1] ^= 1
    with pytest.raises(Exception):
        aead_decrypt(k, bytes(bad), b"aad")
    with pytest.raises(Exception):
        aead_decrypt(k, ct, b"other")


def test_ecdh_agrees_and_invalid_points_rejected():
    a, b = ECKeyPair.generate(), ECKeyPair.generate()
    assert a.exchange(b.public_bytes) == b.exchange(a.public_bytes)
    off_curve = b"\x04" + b"\x01" * 64
    for bad in (off_curve, b"", b"\x00", a.public_bytes[:-1]):
        with pytest.raises(ValueError):
            load_point(bad)


def test_freshness_window_is_two_sided():
    assert is_fresh(1000, 1000, 10)
    assert is_fresh(990, 1000, 10)
    assert not is_fresh(989, 1000, 10)     # too old
    assert not is_fresh(1011, 1000, 10)    # from the future


def test_replay_cache_detects_and_expires():
    c = ReplayCache(window_ms=100)
    assert c.check_and_add(b"a", 0, 0)
    assert not c.check_and_add(b"a", 0, 50)
    assert c.check_and_add(b"a", 0, 1000)          # expired long ago -> forgotten, timestamp check guards it


def test_replay_cache_overflow_refuses():
    c = ReplayCache(window_ms=100, max_entries=2)
    c.check_and_add(b"a", 0, 0)
    c.check_and_add(b"b", 0, 0)
    with pytest.raises(OverflowError):
        c.check_and_add(b"c", 0, 0)


def test_wire_json_roundtrip():
    msg = {"type": "X", "b": b"\x00\xff", "s": "id", "i": 5, "n": {"x": b"1"}}
    assert from_json(to_json(msg)) == msg
    assert payload_size(msg) == 2 + 2 + 8 + 1
