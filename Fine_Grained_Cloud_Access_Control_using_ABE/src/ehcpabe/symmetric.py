"""Symmetric layer: HKDF-SHA256 (RFC 5869) and AES-256-GCM (NIST SP 800-38D).

The pairing part of the scheme produces a GT element ``Z``. Never use that element as a key
directly. It is about 576 bytes with algebraic structure, so it is first hashed into a uniform
256-bit key with HKDF, which acts as the random oracle in the security model.
"""
from __future__ import annotations

import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .errors import IntegrityError

KEY_BYTES = 32    # AES-256
NONCE_BYTES = 12  # 96-bit GCM nonce (the recommended size)
TAG_BYTES = 16    # GCM authentication tag


def hkdf(ikm: bytes, salt: bytes, info: bytes, length: int = KEY_BYTES) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(ikm)


def new_key() -> bytes:
    return os.urandom(KEY_BYTES)


def aead_encrypt(key: bytes, plaintext: bytes, aad: bytes) -> bytes:
    """Return nonce ‖ ciphertext ‖ tag. A fresh random nonce is used every time.

    The nonce is never reused with the same key because every key here (DEK or KEK) is itself
    fresh per level and per encryption.
    """
    nonce = os.urandom(NONCE_BYTES)
    return nonce + AESGCM(key).encrypt(nonce, plaintext, aad)


def aead_decrypt(key: bytes, blob: bytes, aad: bytes) -> bytes:
    if len(blob) < NONCE_BYTES + TAG_BYTES:
        raise IntegrityError("AEAD blob too short")
    try:
        return AESGCM(key).decrypt(blob[:NONCE_BYTES], blob[NONCE_BYTES:], aad)
    except InvalidTag:
        raise IntegrityError("authentication tag mismatch (tampered data or wrong key)") from None
