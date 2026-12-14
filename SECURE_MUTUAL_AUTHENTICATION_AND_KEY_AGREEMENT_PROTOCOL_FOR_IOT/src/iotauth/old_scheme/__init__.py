"""The earlier (vulnerable) scheme: an ICMDS-style cluster key distribution.

See ``docs/PAPER_ALIGNMENT.md``: the exact ICMDS formulas are behind a paywall,
so this baseline reproduces the *flaws the Harbi et al. 2019 paper reports*
(replay, DoS, impersonation, no mutual authentication, no session key
agreement) in a small, readable scheme with the same architecture
(base station -> cluster head -> sensor node, pre-loaded symmetric keys).
"""
from .entities import OldBaseStation, OldClusterHead, OldSensorNode, provision_old_network

__all__ = ["OldBaseStation", "OldClusterHead", "OldSensorNode", "provision_old_network"]
