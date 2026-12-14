"""Exceptions raised when a protocol message is rejected.

Every rejection carries a short machine-readable ``reason`` so that tests and
attack scripts can check *why* a message was refused (for example
``"stale-timestamp"`` versus ``"bad-mac"``).
"""


class ProtocolError(Exception):
    """Base class for every protocol rejection."""

    def __init__(self, reason: str, detail: str = ""):
        self.reason = reason
        self.detail = detail
        super().__init__(f"{reason}: {detail}" if detail else reason)


class AuthenticationError(ProtocolError):
    """A MAC, signature or identity check failed."""


class FreshnessError(ProtocolError):
    """A timestamp is outside the acceptance window, or a message was replayed."""


class StateError(ProtocolError):
    """A message arrived that does not fit the receiver's current state."""


class ResourceError(ProtocolError):
    """The receiver refused because a resource limit was reached."""
