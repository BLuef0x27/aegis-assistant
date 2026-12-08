"""Capability tokens enforce the same per-user authorization at the MCP boundary (M1)."""
import pytest

from aegis.authz import AccessPolicy, User
from aegis.capability import CapabilityError, mint_capability, verify_capability

policy = AccessPolicy.load()
SECRET = "test-signing-secret"


def test_support_capability_allows_reset_but_not_export():
    tok = mint_capability(User("sam", {"support"}), policy, SECRET)
    assert verify_capability(tok, "reset_user_password", SECRET)["sub"] == "sam"
    with pytest.raises(CapabilityError):
        verify_capability(tok, "export_customer_data", SECRET)


def test_employee_capability_excludes_privileged_tools():
    tok = mint_capability(User("alice", {"employee"}), policy, SECRET)
    assert verify_capability(tok, "create_support_ticket", SECRET)
    with pytest.raises(CapabilityError):
        verify_capability(tok, "reset_user_password", SECRET)


def test_tampered_token_rejected():
    tok = mint_capability(User("sam", {"support"}), policy, SECRET)
    body, sig = tok.split(".", 1)
    forged = body + "." + ("A" * len(sig))
    with pytest.raises(CapabilityError):
        verify_capability(forged, "reset_user_password", SECRET)


def test_expired_capability_rejected():
    tok = mint_capability(User("sam", {"support"}), policy, SECRET, ttl=-1)
    with pytest.raises(CapabilityError):
        verify_capability(tok, "reset_user_password", SECRET)


def test_wrong_secret_rejected():
    tok = mint_capability(User("sam", {"support"}), policy, SECRET)
    with pytest.raises(CapabilityError):
        verify_capability(tok, "reset_user_password", "a-different-secret")


def test_missing_token_rejected():
    with pytest.raises(CapabilityError):
        verify_capability("", "reset_user_password", SECRET)
