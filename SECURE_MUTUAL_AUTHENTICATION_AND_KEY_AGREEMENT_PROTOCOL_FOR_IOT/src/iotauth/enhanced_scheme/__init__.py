"""Enhanced scheme: ECC-based Mutual Authentication and Key Agreement (MAKA-style).

Five phases, one module each (same phase names as Harbi et al. 2019):

    initialization.py   Phase 1  system parameters + base-station master key
    key_generation.py   Phase 2  every node creates its long-term ECC key pair
    registration.py     Phase 3  BS gives each node a registration secret RS_i
    authentication.py   Phase 4  M1..M5 handshake: SN <-> CH <-> BS mutual authentication
    session_key.py      Phase 5  ECDH session key + key confirmation

plus
    messages.py         every MAC formula in one place (easy to swap for the paper's exact ones)
    secure_channel.py   AES-GCM data channel protected by the session key
    maintenance.py      device revocation and key update
"""
from .authentication import BaseStation, ClusterHead, SensorNode
from .initialization import SystemParams
from .registration import provision_enhanced_network

__all__ = ["BaseStation", "ClusterHead", "SensorNode", "SystemParams", "provision_enhanced_network"]
