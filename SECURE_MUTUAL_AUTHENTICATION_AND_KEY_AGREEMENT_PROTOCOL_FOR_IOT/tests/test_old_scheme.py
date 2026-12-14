from iotauth.old_scheme import provision_old_network
from iotauth.runner import old_handshake


def test_old_scheme_works_when_nobody_attacks():
    bs, chs, sns = provision_old_network()
    old_handshake(bs, chs["CH-1"], sns["SN-1"])
    assert chs["CH-1"].open_data(sns["SN-1"].seal_data(b"x=1")) == b"x=1"


def test_old_token_is_static():
    bs, chs, sns = provision_old_network()
    assert sns["SN-1"].start_join() == sns["SN-1"].start_join()
