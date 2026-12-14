"""Phase 4 deliverable: every attack succeeds on the old scheme and is blocked on the enhanced one."""
import pytest

from attacks import dos, forward_secrecy, impersonation, mitm, no_mutual_auth, replay

MODULES = [replay, impersonation, dos, mitm, no_mutual_auth, forward_secrecy]


@pytest.mark.parametrize("mod", MODULES, ids=lambda m: m.__name__.split(".")[-1])
def test_attack_succeeds_on_old_scheme(mod):
    assert mod.attack_old().outcome == "SUCCESS"


@pytest.mark.parametrize("mod", MODULES, ids=lambda m: m.__name__.split(".")[-1])
def test_attack_blocked_on_enhanced_scheme(mod):
    assert mod.attack_enhanced().outcome == "BLOCKED"
