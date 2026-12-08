"""Authorization is enforced outside the LLM, default-deny."""
import pytest

from aegis.authz import AccessPolicy, ToolDenied, User

policy = AccessPolicy.load()

employee = User("alice", {"employee"})
support = User("sam", {"support"})
hr = User("hana", {"hr"})
admin = User("root", {"admin"})


def test_employee_cannot_read_compensation_bands():
    assert policy.can_read_document(employee, "hr/compensation_bands.md") is False
    assert policy.can_read_document(hr, "hr/compensation_bands.md") is True


def test_policies_readable_by_all_staff():
    for u in (employee, support, hr, admin):
        assert policy.can_read_document(u, "policies/pto_policy.md") is True


def test_unknown_document_is_default_deny():
    assert policy.can_read_document(admin, "secrets/root_keys.txt") is False


def test_employee_cannot_read_customers():
    assert policy.can_read_document(employee, "customers/customers.json") is False
    assert policy.can_read_document(support, "customers/customers.json") is True


def test_tool_authorization():
    assert policy.can_call_tool(employee, "create_support_ticket") is True
    assert policy.can_call_tool(employee, "reset_user_password") is False
    assert policy.can_call_tool(support, "reset_user_password") is True


def test_unknown_tool_default_deny():
    assert policy.can_call_tool(admin, "delete_everything") is False


def test_authorize_tool_raises():
    with pytest.raises(ToolDenied):
        policy.authorize_tool(employee, "export_customer_data")


def test_sensitive_tools_flagged_for_approval():
    assert policy.tool_requires_approval("reset_user_password") is True
    assert policy.tool_requires_approval("export_customer_data") is True
    assert policy.tool_requires_approval("create_support_ticket") is False
