"""Exceptions. Each one names a *different* reason that an operation failed."""


class EHCPABEError(Exception):
    """Base class for every error raised by this package."""


class PolicyError(EHCPABEError, ValueError):
    """The policy string or tree is malformed (bad syntax, bad threshold, duplicate label, ...)."""


class AccessDenied(EHCPABEError):
    """The key's attributes do not satisfy the policy of the requested level(s).

    This is decided *before* any cryptography, from the public policy tree.
    """


class IntegrityError(EHCPABEError):
    """The attributes satisfy the policy, but the cryptography did not check out.

    Causes: a tampered ciphertext, a key from a different authority, or a "Frankenstein" key
    pieced together from several users (a collusion attempt). The AES-GCM tag caught it.
    """


class ExtensionError(EHCPABEError):
    """A requested policy extension is invalid or would be insecure."""
