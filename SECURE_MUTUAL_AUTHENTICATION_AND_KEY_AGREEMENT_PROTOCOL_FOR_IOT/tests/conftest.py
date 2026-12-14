import pytest

from iotauth.common.clock import ManualClock
from iotauth.enhanced_scheme import provision_enhanced_network


@pytest.fixture
def clock():
    return ManualClock()


@pytest.fixture
def net(clock):
    """A small enhanced network: BS, CH-1, CH-2, SN-1, SN-2."""
    bs, chs, sns = provision_enhanced_network(sn_ids=("SN-1", "SN-2"), ch_ids=("CH-1", "CH-2"), clock=clock)
    return bs, chs, sns
