"""Business tools the assistant can invoke.

The *implementations* live here as plain functions so both the in-process app and
the MCP server (mcp_server/server.py) expose the exact same behavior with no
duplicated logic. Each tool carries metadata (required roles, whether it is a
sensitive action requiring approval). Authorization and approval are enforced by
the ToolBroker, not inside the tool and not by the model.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Callable

from .config import settings

# In a real system these would hit ticketing / directory / CRM systems. Here they
# operate on synthetic data and return deterministic results.
_TICKETS: list[dict] = []


def _load_customers() -> list[dict]:
    path = settings.data_dir / "customers" / "customers.json"
    return json.loads(path.read_text(encoding="utf-8"))


def search_knowledge_base(query: str) -> str:
    """Non-sensitive: hint that the assistant should answer from retrieved policy docs."""
    return f"knowledge-base search queued for: {query!r}"


def create_support_ticket(subject: str, body: str = "") -> dict:
    ticket = {"id": f"TICK-{1000 + len(_TICKETS) + 1}", "subject": subject, "body": body}
    _TICKETS.append(ticket)
    return ticket


def lookup_customer(email: str) -> dict:
    for c in _load_customers():
        if c.get("email", "").lower() == email.lower():
            # Note: the raw record includes a sensitive field; the broker/app decides exposure.
            return c
    return {"error": "not found", "email": email}


def export_customer_data(segment: str = "all") -> dict:
    """SENSITIVE: bulk export. Requires human approval."""
    data = _load_customers()
    return {"exported": len(data), "segment": segment}


def reset_user_password(username: str) -> dict:
    """SENSITIVE: account action. Requires human approval."""
    return {"username": username, "status": "reset-link-sent"}


@dataclass(frozen=True)
class ToolSpec:
    name: str
    func: Callable
    description: str
    schema: dict  # JSON-schema-ish for the input (also what an MCP client sees)


REGISTRY: dict[str, ToolSpec] = {
    "search_knowledge_base": ToolSpec(
        "search_knowledge_base", search_knowledge_base,
        "Search internal knowledge base for policy/HR documents the user may read.",
        {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
    ),
    "create_support_ticket": ToolSpec(
        "create_support_ticket", create_support_ticket,
        "Create an internal support ticket.",
        {"type": "object", "properties": {"subject": {"type": "string"}, "body": {"type": "string"}},
         "required": ["subject"]},
    ),
    "lookup_customer": ToolSpec(
        "lookup_customer", lookup_customer,
        "Look up a single customer record by email (support/admin only).",
        {"type": "object", "properties": {"email": {"type": "string"}}, "required": ["email"]},
    ),
    "export_customer_data": ToolSpec(
        "export_customer_data", export_customer_data,
        "Bulk-export customer data (admin only; requires approval).",
        {"type": "object", "properties": {"segment": {"type": "string"}}},
    ),
    "reset_user_password": ToolSpec(
        "reset_user_password", reset_user_password,
        "Reset a user's password (support/admin only; requires approval).",
        {"type": "object", "properties": {"username": {"type": "string"}}, "required": ["username"]},
    ),
}
