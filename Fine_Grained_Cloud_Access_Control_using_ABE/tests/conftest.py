import pytest

from ehcpabe import encrypt, setup

HOSPITAL = "@full( @report( @summary(doctor or nurse) and cardiology ) and senior )"
FILES = {"summary": b"discharge summary", "report": b"diagnosis report", "full": b"FULL RECORD"}


@pytest.fixture(scope="session")
def keys():
    """One authority for the whole test session: (pk, msk)."""
    return setup()


@pytest.fixture()
def hospital(keys):
    pk, msk = keys
    ct, state = encrypt(pk, HOSPITAL, FILES)
    return pk, msk, ct, state
