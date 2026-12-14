"""Cryptographic primitives used by both schemes.

Everything comes from the audited ``cryptography`` library: we never implement
low-level crypto ourselves. This module only gives the primitives the short
names used in protocol papers:

    H(...)          SHA-256 hash over length-prefixed fields
    MAC(k, ...)     HMAC-SHA-256 over length-prefixed fields
    KDF(...)        HKDF-SHA-256 (RFC 5869)
    AEAD            AES-256-GCM (NIST SP 800-38D): encryption + integrity
    CTR             AES-128-CTR, *no integrity*: used ONLY by the old scheme
    ECC             NIST P-256 (secp256r1): key pairs, ECDH, ECDSA
"""
from __future__ import annotations

import hashlib
import hmac
import os
from dataclasses import dataclass

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .encoding import Part, encode

CURVE = ec.SECP256R1()
POINT_LEN = 65        # uncompressed P-256 point: 0x04 || X (32 bytes) || Y (32 bytes)
HASH_LEN = 32         # SHA-256 output
GCM_NONCE_LEN = 12    # 96-bit nonce recommended by NIST SP 800-38D
GCM_TAG_LEN = 16


# ---------------------------------------------------------------- hashing / MAC
def H(*parts: Part) -> bytes:
    """One-way hash over unambiguously encoded fields."""
    return hashlib.sha256(encode(*parts)).digest()


def MAC(key: bytes, *parts: Part) -> bytes:
    """HMAC-SHA-256: only someone holding ``key`` can compute it."""
    return hmac.new(key, encode(*parts), hashlib.sha256).digest()


def mac_ok(key: bytes, tag: bytes, *parts: Part) -> bool:
    """Constant-time MAC check.

    ``==`` on bytes stops at the first differing byte, so the time it takes
    leaks how many leading bytes were right (a timing side channel).
    ``hmac.compare_digest`` always takes the same time.
    """
    return hmac.compare_digest(MAC(key, *parts), tag)


def KDF(ikm: bytes, salt: bytes, info: bytes, length: int = 32) -> bytes:
    """HKDF: turn raw secret material (e.g. an ECDH output) into a uniform key."""
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(ikm)


def random_bytes(n: int) -> bytes:
    return os.urandom(n)


# ---------------------------------------------------------------- AEAD (AES-GCM)
def aead_encrypt(key: bytes, plaintext: bytes, aad: bytes, nonce: bytes | None = None) -> bytes:
    """Returns nonce || ciphertext || tag. ``aad`` is authenticated, not encrypted."""
    nonce = nonce if nonce is not None else os.urandom(GCM_NONCE_LEN)
    if len(nonce) != GCM_NONCE_LEN:
        raise ValueError("GCM nonce must be 12 bytes")
    return nonce + AESGCM(key).encrypt(nonce, plaintext, aad)


def aead_decrypt(key: bytes, blob: bytes, aad: bytes) -> bytes:
    """Raises ``InvalidTag`` if a single bit of nonce, ciphertext, tag or aad changed."""
    if len(blob) < GCM_NONCE_LEN + GCM_TAG_LEN:
        raise InvalidTag()
    nonce, ct = blob[:GCM_NONCE_LEN], blob[GCM_NONCE_LEN:]
    return AESGCM(key).decrypt(nonce, ct, aad)


# ---------------------------------------------------------------- legacy CTR (no integrity)
def ctr_encrypt(key: bytes, plaintext: bytes) -> bytes:
    """AES-CTR. Confidentiality ONLY: anyone can flip ciphertext bits and the
    same plaintext bits flip after decryption (malleability). Old scheme only."""
    iv = os.urandom(16)
    enc = Cipher(algorithms.AES(key), modes.CTR(iv)).encryptor()
    return iv + enc.update(plaintext) + enc.finalize()


def ctr_decrypt(key: bytes, blob: bytes) -> bytes:
    iv, ct = blob[:16], blob[16:]
    dec = Cipher(algorithms.AES(key), modes.CTR(iv)).decryptor()
    return dec.update(ct) + dec.finalize()


# ---------------------------------------------------------------- ECC
@dataclass
class ECKeyPair:
    """An elliptic-curve key pair: private scalar d and public point Q = d*G."""

    private: ec.EllipticCurvePrivateKey

    @classmethod
    def generate(cls) -> "ECKeyPair":
        return cls(ec.generate_private_key(CURVE))

    @property
    def public_bytes(self) -> bytes:
        return point_to_bytes(self.private.public_key())

    def private_scalar_bytes(self) -> bytes:
        return self.private.private_numbers().private_value.to_bytes(32, "big")

    def exchange(self, peer_point: bytes) -> bytes:
        """ECDH: shared = d_self * Q_peer (the x-coordinate, 32 bytes)."""
        return self.private.exchange(ec.ECDH(), load_point(peer_point))

    def sign(self, *parts: Part) -> bytes:
        return self.private.sign(encode(*parts), ec.ECDSA(hashes.SHA256()))

    def to_pem(self) -> bytes:
        return self.private.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )

    @classmethod
    def from_pem(cls, pem: bytes) -> "ECKeyPair":
        key = serialization.load_pem_private_key(pem, password=None)
        if not isinstance(key, ec.EllipticCurvePrivateKey):
            raise ValueError("not an EC key")
        return cls(key)


def point_to_bytes(pub: ec.EllipticCurvePublicKey) -> bytes:
    return pub.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def load_point(data: bytes) -> ec.EllipticCurvePublicKey:
    """Parse AND validate a received point.

    ``from_encoded_point`` checks that the point is really on P-256. Skipping
    that check enables the *invalid-curve attack*: the attacker sends a point on
    a weaker curve and learns bits of our private key from the ECDH result.
    """
    try:
        return ec.EllipticCurvePublicKey.from_encoded_point(CURVE, bytes(data))
    except Exception as exc:  # noqa: BLE001 - normalise every parse failure
        raise ValueError(f"invalid EC point: {exc}") from exc


def verify_signature(public_point: bytes, signature: bytes, *parts: Part) -> bool:
    try:
        load_point(public_point).verify(signature, encode(*parts), ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError):
        return False


__all__ = [
    "H", "MAC", "mac_ok", "KDF", "random_bytes",
    "aead_encrypt", "aead_decrypt", "InvalidTag",
    "ctr_encrypt", "ctr_decrypt",
    "ECKeyPair", "load_point", "point_to_bytes", "verify_signature",
    "CURVE", "POINT_LEN", "HASH_LEN",
]
