"""iotauth: Secure Mutual Authentication & Key Agreement Protocol for IoT.

Sub-packages
------------
common           shared building blocks (encoding, crypto, clock, replay cache, errors)
old_scheme       the earlier, vulnerable cluster-based key distribution scheme (ICMDS-style baseline)
enhanced_scheme  the enhanced ECC-based mutual authentication and key agreement scheme (MAKA-style)
entities         network processes (base station, cluster head, sensor node) talking over TCP
runner           in-memory handshake runner with an attacker "tap" used by attacks, tests and benchmarks
"""
__version__ = "1.0.0"
