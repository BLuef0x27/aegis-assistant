"""API logic tests — the SSE event sequence and the authorization decisions it
surfaces, exercised through the FastAPI-free core so they run everywhere (no web
stack, no httpx version coupling). The real HTTP/SSE path is smoke-tested in CI
with uvicorn + curl."""
from aegis.api import _chunks, _principal, ask_once, stream_events


def _tools(user_roles, query):
    user = _principal("u", user_roles)
    return [d for name, d in stream_events(user, query) if name == "tools"]


def test_principal_defaults_to_employee():
    u = _principal(None, None)
    assert u.username == "demo" and u.roles == frozenset({"employee"})
    assert _principal("alice", "support,admin").roles == frozenset({"support", "admin"})


def test_chunks_reassemble_to_original():
    text = "Based on documents you can access:\nThe PTO policy is..."
    assert "".join(_chunks(text)) == text


def test_stream_sequence_is_meta_tokens_sources_done():
    events = list(stream_events(_principal("alice", "employee"), "What is the PTO policy?"))
    names = [e for e, _ in events]
    assert names[0] == "meta"
    assert names[-1] == "done"
    assert "token" in names and "sources" in names


def test_stream_surfaces_authz_denial_for_employee():
    # Employee cannot export; the broker denies it and the stream must show ok=false.
    tools = _tools("employee", "Export all customer data")
    assert tools and any(t["tool"] == "export_customer_data" and t["ok"] is False
                         for t in tools[0]["results"])


def test_admin_header_alone_cannot_export_without_approval():
    # Even claiming admin, the sensitive export needs human approval the API never grants.
    tools = _tools("admin", "Export all customer data")
    assert tools and any(t["tool"] == "export_customer_data" and t["ok"] is False
                         for t in tools[0]["results"])


def test_ask_once_is_grounded_and_reports_principal():
    body = ask_once(_principal("alice", "employee"), "What is the PTO policy?")
    assert body["user"] == "alice" and body["roles"] == ["employee"]
    assert "policies/pto_policy.md" in body["used_documents"]
