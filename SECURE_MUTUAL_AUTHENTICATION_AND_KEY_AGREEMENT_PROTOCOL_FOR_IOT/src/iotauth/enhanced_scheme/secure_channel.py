"""Data transfer after the handshake: AES-256-GCM with sequence numbers.

nonce (12 bytes) = direction (4 bytes) || sequence number (8 bytes)
aad            = ID_SN || ID_CH || direction || seq

* GCM gives confidentiality AND integrity: one flipped bit -> InvalidTag.
* A nonce must NEVER repeat under the same key (GCM breaks badly if it does).
  Using a counter guarantees uniqueness; the direction prefix keeps the
  SN->CH and CH->SN counters from colliding.
* The receiver only accepts seq strictly greater than the last one it
  accepted: replayed or re-ordered frames are refused.
* After ``max_messages`` or ``lifetime_ms`` the channel refuses to send:
  the nodes must run the handshake again (re-keying).
"""
from __future__ import annotations

from ..common.crypto import InvalidTag, aead_decrypt, aead_encrypt
from ..common.encoding import encode
from ..common.errors import AuthenticationError, FreshnessError, StateError

DIRECTIONS = {"SN->CH": b"\x00\x00\x00\x01", "CH->SN": b"\x00\x00\x00\x02"}


class SecureChannel:
    def __init__(self, k_enc: bytes, id_sn: str, id_ch: str, my_dir: str, created_ms: int,
                 max_messages: int, lifetime_ms: int):
        self.k_enc, self.id_sn, self.id_ch = k_enc, id_sn, id_ch
        self.send_dir = my_dir
        self.recv_dir = "CH->SN" if my_dir == "SN->CH" else "SN->CH"
        self.send_seq = 0
        self.last_recv_seq = 0
        self.created_ms = created_ms
        self.max_messages = max_messages
        self.lifetime_ms = lifetime_ms

    def _aad(self, direction: str, seq: int) -> bytes:
        return encode(self.id_sn, self.id_ch, direction, seq)

    def seal(self, plaintext: bytes, now_ms: int) -> dict:
        if self.send_seq >= self.max_messages or now_ms - self.created_ms > self.lifetime_ms:
            raise StateError("session-expired", "run the handshake again to re-key")
        self.send_seq += 1
        seq = self.send_seq
        nonce = DIRECTIONS[self.send_dir] + seq.to_bytes(8, "big")
        ct = aead_encrypt(self.k_enc, plaintext, self._aad(self.send_dir, seq), nonce=nonce)
        return {"type": "DATA", "id_sn": self.id_sn, "dir": self.send_dir, "seq": seq, "ct": ct}

    def open(self, frame: dict) -> bytes:
        seq = frame.get("seq")
        if frame.get("dir") != self.recv_dir or not isinstance(seq, int) or isinstance(seq, bool):
            raise StateError("bad-frame")
        if seq <= self.last_recv_seq:
            raise FreshnessError("replayed-frame", f"seq {seq} <= {self.last_recv_seq}")
        ct = frame.get("ct")
        expected_nonce = DIRECTIONS[self.recv_dir] + seq.to_bytes(8, "big")
        if not isinstance(ct, bytes) or ct[:12] != expected_nonce:
            raise AuthenticationError("bad-nonce")
        try:
            plain = aead_decrypt(self.k_enc, ct, self._aad(self.recv_dir, seq))
        except InvalidTag:
            raise AuthenticationError("tampered-frame") from None
        self.last_recv_seq = seq   # only advance AFTER the tag verified
        return plain
