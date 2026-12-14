"""EH-CP-ABE: Extendable Hierarchical Ciphertext-Policy Attribute-Based Encryption.

Implementation of the ideas in Xiao et al., "Attribute-Based Hierarchical Access Control With
Extendable Policy", IEEE TIFS 2022, built on BSW07 CP-ABE and FH-CP-ABE, using BLS12-381 pairings.

Quick start::

    from ehcpabe import setup, keygen, encrypt, decrypt
    pk, msk = setup()
    policy = "@full( @report( @summary(doctor or nurse) and cardiology ) and senior )"
    ct, owner_state = encrypt(pk, policy, {"summary": b"..", "report": b"..", "full": b".."})
    sk = keygen(pk, msk, ["doctor", "cardiology"])
    decrypt(sk, ct)     # -> {"summary": b"..", "report": b".."}
"""
from .authority import keygen, setup
from .decrypt import can_decrypt, decrypt
from .encrypt import encrypt
from .errors import AccessDenied, EHCPABEError, ExtensionError, IntegrityError, PolicyError
from .extend import (diff_ciphertexts, extend_external, extend_internal_attach,
                     extend_internal_graft)
from .keys import Ciphertext, MasterKey, OwnerState, PublicKey, SecretKey
from .pairing import get_group
from .policy import AccessTree, accessible_levels, derived_access_risks

__version__ = "1.0.0"
__all__ = [
    "setup", "keygen", "encrypt", "decrypt", "can_decrypt",
    "extend_external", "extend_internal_attach", "extend_internal_graft", "diff_ciphertexts",
    "AccessTree", "accessible_levels", "derived_access_risks", "get_group",
    "PublicKey", "MasterKey", "SecretKey", "Ciphertext", "OwnerState",
    "EHCPABEError", "PolicyError", "AccessDenied", "IntegrityError", "ExtensionError",
]
