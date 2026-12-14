"""Functional and negative tests for the enhanced scheme (plan Phase 4)."""
import os

import pytest

from iotauth.common.crypto import ECKeyPair
from iotauth.common.errors import AuthenticationError, FreshnessError, ResourceError, StateError
from iotauth.enhanced_scheme import SystemParams, provision_enhanced_network
from iotauth.enhanced_scheme.authentication import ClusterHead, SensorNode
from iotauth.enhanced_scheme.registration import Credentials
from iotauth.runner import enhanced_handshake, record


def handshake(net, sn="SN-1", ch="CH-1", tap=None):
    bs, chs, sns = net
    return enhanced_handshake(bs, chs[ch], sns[sn], tap)


# ------------------------------------------------------------ happy path
def test_correct_login_establishes_matching_keys(net):
    bs, chs, sns = net
    assert handshake(net)["type"] == "OK"
    sn, ch = sns["SN-1"], chs["CH-1"]
    assert sn.channel.k_enc == ch.sessions["SN-1"].k_enc
    assert ch.open_data(sn.seal_data(b"t=21")) == b"t=21"
    assert sn.open_data(ch.seal_data("SN-1", b"ack")) == b"ack"


def test_each_session_gets_a_new_key(net):
    bs, chs, sns = net
    handshake(net)
    k1 = sns["SN-1"].channel.k_enc
    handshake(net)
    assert sns["SN-1"].channel.k_enc != k1


def test_two_sensors_two_clusters(net):
    handshake(net, "SN-1", "CH-1")
    handshake(net, "SN-2", "CH-2")
    bs, chs, sns = net
    assert "SN-1" in chs["CH-1"].sessions and "SN-2" in chs["CH-2"].sessions


def test_ephemeral_keys_are_erased(net):
    bs, chs, sns = net
    handshake(net)
    assert sns["SN-1"].pending is None
    assert chs["CH-1"].pending == {}


def test_clock_skew_inside_window_is_tolerated(net, clock):
    bs, chs, sns = net
    m1 = sns["SN-1"].start_auth("CH-1")
    clock.advance(1_500)                       # 1.5 s network delay / skew < 2 s window
    m3 = bs.on_m2(chs["CH-1"].on_m1(m1))
    sns["SN-1"].on_m4(chs["CH-1"].on_m3(m3))


# ------------------------------------------------------------ wrong secret / wrong device
def test_wrong_secret_is_rejected(net, clock):
    bs, chs, sns = net
    sn = sns["SN-1"]
    sn.creds = Credentials(sn.id, "SN", os.urandom(32), 0, "BS", bs.public)   # "wrong password"
    with pytest.raises(AuthenticationError) as e:
        handshake(net)
    assert e.value.reason == "bad-mac1"


def test_unregistered_device_is_rejected(net, clock):
    bs, chs, sns = net
    kp = ECKeyPair.generate()
    rogue = SensorNode(kp, Credentials("SN-ROGUE", "SN", os.urandom(32), 0, "BS", bs.public), SystemParams(), clock)
    with pytest.raises(AuthenticationError) as e:
        enhanced_handshake(bs, chs["CH-1"], rogue)
    assert e.value.reason == "unknown-node"


def test_sensor_cannot_act_as_cluster_head(net, clock):
    bs, chs, sns = net
    sn = sns["SN-2"]
    fake_ch = ClusterHead(sn.keypair, Credentials("SN-2", "CH", sn.creds.rs, 0, "BS", bs.public), SystemParams(), clock)
    fake_ch.id = "SN-2"
    m1 = sns["SN-1"].start_auth("SN-2")
    with pytest.raises(AuthenticationError) as e:
        bs.on_m2(fake_ch.on_m1(m1))
    assert e.value.reason == "wrong-role"


# ------------------------------------------------------------ freshness
def test_expired_timestamp(net, clock):
    bs, chs, sns = net
    m1 = sns["SN-1"].start_auth("CH-1")
    clock.advance(5_000)
    with pytest.raises(FreshnessError) as e:
        chs["CH-1"].on_m1(m1)
    assert e.value.reason == "stale-timestamp"


def test_future_timestamp(net, clock):
    bs, chs, sns = net
    clock.advance(10_000)
    m1 = sns["SN-1"].start_auth("CH-1")
    clock.advance(-10_000)
    with pytest.raises(FreshnessError):
        chs["CH-1"].on_m1(m1)


def test_replayed_message_within_window(net):
    log = []
    handshake(net, tap=record(log))
    bs, chs, sns = net
    with pytest.raises(FreshnessError):
        chs["CH-1"].on_m1(log[0][1])
    with pytest.raises(FreshnessError):
        bs.on_m2(log[1][1])


def test_old_m4_not_accepted_in_new_session(net):
    log = []
    handshake(net, tap=record(log))
    bs, chs, sns = net
    sns["SN-1"].start_auth("CH-1")
    with pytest.raises(AuthenticationError):
        sns["SN-1"].on_m4(log[3][1])


# ------------------------------------------------------------ tampering
@pytest.mark.parametrize("label,field", [
    ("M1", "id_sn"), ("M1", "t1"), ("M1", "r_sn"), ("M1", "mac1"),
    ("M2", "r_ch"), ("M2", "mac2"),
    ("M3", "auth_ch"), ("M3", "auth_sn"),
    ("M4", "r_ch"), ("M4", "conf_ch"), ("M4", "auth_sn"),
    ("M5", "conf_sn"),
])
def test_tampered_field_breaks_handshake(net, label, field):
    def tamper(lbl, msg):
        if lbl.startswith(label):
            v = msg[field]
            if isinstance(v, bytes):
                msg[field] = v[:-1] + bytes([v[-1] ^ 1])
            elif isinstance(v, int):
                msg[field] = v + 1
            else:
                msg[field] = "SN-2"
        return msg

    with pytest.raises((AuthenticationError, FreshnessError, StateError, ValueError)):
        handshake(net, tap=tamper)


def test_tampered_data_frame(net):
    handshake(net)
    bs, chs, sns = net
    f = sns["SN-1"].seal_data(b"hello")
    f["ct"] = f["ct"][:-1] + bytes([f["ct"][-1] ^ 1])
    with pytest.raises(AuthenticationError):
        chs["CH-1"].open_data(f)


def test_replayed_data_frame(net):
    handshake(net)
    bs, chs, sns = net
    f1, f2 = sns["SN-1"].seal_data(b"a"), sns["SN-1"].seal_data(b"b")
    chs["CH-1"].open_data(f2)
    with pytest.raises(FreshnessError):
        chs["CH-1"].open_data(f2)          # exact replay
    with pytest.raises(FreshnessError):
        chs["CH-1"].open_data(f1)          # older frame delivered late


def test_frame_seq_tamper_without_key_fails(net):
    handshake(net)
    bs, chs, sns = net
    f = sns["SN-1"].seal_data(b"a")
    f["seq"] = 99
    with pytest.raises(AuthenticationError):
        chs["CH-1"].open_data(f)


# ------------------------------------------------------------ malformed input
@pytest.mark.parametrize("mutate", [
    lambda m: m.pop("mac1"),
    lambda m: m.update(t1="yesterday"),
    lambda m: m.update(t1=True),
    lambda m: m.update(r_sn="not-bytes"),
])
def test_malformed_m1(net, mutate):
    bs, chs, sns = net
    m1 = sns["SN-1"].start_auth("CH-1")
    mutate(m1)
    with pytest.raises(ValueError):
        chs["CH-1"].on_m1(m1)


def test_invalid_curve_point_in_m4(net):
    bs, chs, sns = net

    def bad_point(lbl, msg):
        if lbl.startswith("M4"):
            msg["r_ch"] = b"\x04" + b"\x01" * 64
        return msg

    with pytest.raises((AuthenticationError, ValueError)):
        handshake(net, tap=bad_point)


def test_m1_for_other_cluster_head_refused(net):
    bs, chs, sns = net
    m1 = sns["SN-1"].start_auth("CH-2")
    with pytest.raises(StateError):
        chs["CH-1"].on_m1(m1)


# ------------------------------------------------------------ state / resources
def test_m3_without_pending_session(net):
    bs, chs, sns = net
    with pytest.raises((StateError, ValueError)):
        chs["CH-1"].on_m3({"type": "M3", "id_sn": "SN-1", "t3": 0, "sid": b"x", "auth_ch": b"", "auth_sn": b""})


def test_forged_m1_does_not_clobber_genuine_handshake(net, clock):
    bs, chs, sns = net
    ch, sn = chs["CH-1"], sns["SN-1"]
    m1 = sn.start_auth("CH-1")
    m2 = ch.on_m1(m1)
    forged = dict(m1, r_sn=ECKeyPair.generate().public_bytes, mac1=os.urandom(32))
    ch.on_m1(forged)                         # attacker's copy creates its own half-open entry
    m4 = ch.on_m3(bs.on_m2(m2))              # genuine one still completes
    ch.on_m5(sn.on_m4(m4))
    assert "SN-1" in ch.sessions


def test_pending_cap(clock):
    bs, chs, sns = provision_enhanced_network(clock=clock, params=SystemParams(max_pending_per_ch=3))
    ch = chs["CH-1"]
    for _ in range(3):
        ch.on_m1(dict(sns["SN-1"].start_auth("CH-1"), mac1=os.urandom(32)))
    with pytest.raises(ResourceError):
        ch.on_m1(sns["SN-1"].start_auth("CH-1"))
    clock.advance(5_000)                      # half-open entries expire
    ch.on_m1(sns["SN-1"].start_auth("CH-1"))


def test_session_expiry_forces_rekey(clock):
    bs, chs, sns = provision_enhanced_network(clock=clock, params=SystemParams(session_max_messages=2))
    enhanced_handshake(bs, chs["CH-1"], sns["SN-1"])
    sn = sns["SN-1"]
    sn.seal_data(b"1")
    sn.seal_data(b"2")
    with pytest.raises(StateError):
        sn.seal_data(b"3")


def test_registration_rejects_duplicates_and_bad_keys(net):
    bs, _, _ = net
    with pytest.raises(ValueError):
        bs.register("SN-1", "SN", ECKeyPair.generate().public_bytes)
    with pytest.raises(ValueError):
        bs.register("SN-9", "SN", b"junk")
    with pytest.raises(ValueError):
        bs.register("SN-9", "ADMIN", ECKeyPair.generate().public_bytes)
