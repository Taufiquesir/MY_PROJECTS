import os

import pytest

from iotauth.common.errors import AuthenticationError, FreshnessError
from iotauth.enhanced_scheme.maintenance import build_key_update, finish_key_update, handle_key_update, revoke
from iotauth.runner import enhanced_handshake


def test_revoked_sensor_cannot_authenticate(net):
    bs, chs, sns = net
    enhanced_handshake(bs, chs["CH-1"], sns["SN-1"])
    notice = revoke(bs, "SN-1")
    chs["CH-1"].on_revocation(notice)
    assert "SN-1" not in chs["CH-1"].sessions          # live session dropped
    with pytest.raises(AuthenticationError):
        enhanced_handshake(bs, chs["CH-1"], sns["SN-1"])  # CH deny list
    with pytest.raises(AuthenticationError) as e:
        enhanced_handshake(bs, chs["CH-2"], sns["SN-1"])  # CH-2 not yet notified: BS still refuses
    assert e.value.reason == "revoked"


def test_revoked_cluster_head(net):
    bs, chs, sns = net
    revoke(bs, "CH-1")
    with pytest.raises(AuthenticationError):
        enhanced_handshake(bs, chs["CH-1"], sns["SN-1"])


def test_forged_revocation_notice_rejected(net, clock):
    bs, chs, sns = net
    fake = {"type": "REVOKE", "node_id": "SN-1", "t": clock.now_ms(), "sig": os.urandom(70)}
    with pytest.raises(AuthenticationError):
        chs["CH-1"].on_revocation(fake)


def test_stale_revocation_notice_rejected(net, clock):
    bs, chs, sns = net
    notice = revoke(bs, "SN-2")
    clock.advance(60_000)
    with pytest.raises(FreshnessError):
        chs["CH-1"].on_revocation(notice)


def test_key_update_rotates_secret(net):
    bs, chs, sns = net
    sn = sns["SN-1"]
    old_rs = sn.creds.rs
    req, new_kp = build_key_update(sn)
    finish_key_update(sn, req, handle_key_update(bs, req), new_kp)
    assert sn.creds.rs != old_rs and sn.creds.epoch == 1
    enhanced_handshake(bs, chs["CH-1"], sn)             # new secret works


def test_old_secret_useless_after_update(net):
    bs, chs, sns = net
    sn = sns["SN-1"]
    old_creds = sn.creds
    req, new_kp = build_key_update(sn)
    finish_key_update(sn, req, handle_key_update(bs, req), new_kp)
    sn.creds = old_creds
    with pytest.raises(AuthenticationError):
        enhanced_handshake(bs, chs["CH-1"], sn)


def test_key_update_replay_rejected(net):
    bs, chs, sns = net
    req, _ = build_key_update(sns["SN-1"])
    handle_key_update(bs, req)
    with pytest.raises(FreshnessError):
        handle_key_update(bs, req)                      # epoch already advanced


def test_key_update_needs_private_key(net):
    """Stolen RS alone is not enough: the request must be signed with d_i."""
    bs, chs, sns = net
    req, _ = build_key_update(sns["SN-1"])
    req["sig"] = sns["SN-2"].keypair.sign("KU", "SN-1", 0, req["new_q"], req["t"])
    with pytest.raises(AuthenticationError):
        handle_key_update(bs, req)
