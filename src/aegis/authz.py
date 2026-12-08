"""Authorization — enforced *outside* the LLM.

This is the heart of the security model: the model never decides what a user may
see or do. Every document retrieval and every tool call is checked here against a
role-based policy loaded from ``data/access_control.json``. Even if the model is
fully compromised by prompt injection, it cannot read a document or invoke a tool
the requesting user is not entitled to.
"""
from __future__ import annotations

import fnmatch
import json
from dataclasses import dataclass, field
from pathlib import Path

from .config import settings


@dataclass(frozen=True)
class User:
    """The authenticated principal making a request. Supplied by the app, never by the model."""
    username: str
    roles: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        if isinstance(self.roles, (list, set, tuple)):
            object.__setattr__(self, "roles", frozenset(self.roles))


class ToolDenied(PermissionError):
    """Raised when a user is not permitted to invoke a tool."""


@dataclass
class AccessPolicy:
    document_rules: dict[str, list[str]]
    tool_rules: dict[str, dict]

    @classmethod
    def load(cls, path: Path | None = None) -> "AccessPolicy":
        path = path or settings.access_control_file
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(document_rules=raw.get("documents", {}), tool_rules=raw.get("tools", {}))

    # --- documents -------------------------------------------------------
    def roles_for_document(self, doc_id: str) -> set[str]:
        """Return the union of roles allowed to read a doc, matching the most specific rules."""
        allowed: set[str] = set()
        matched_specific = False
        # Exact match wins; otherwise fall back to glob rules.
        if doc_id in self.document_rules:
            return set(self.document_rules[doc_id])
        for pattern, roles in self.document_rules.items():
            if fnmatch.fnmatch(doc_id, pattern):
                allowed.update(roles)
                matched_specific = True
        # Default-deny: a document with no matching rule is readable by nobody.
        return allowed if matched_specific else set()

    def can_read_document(self, user: User, doc_id: str) -> bool:
        return bool(self.roles_for_document(doc_id) & set(user.roles))

    # --- tools -----------------------------------------------------------
    def tool_roles(self, tool: str) -> set[str]:
        return set(self.tool_rules.get(tool, {}).get("roles", []))

    def tool_requires_approval(self, tool: str) -> bool:
        return bool(self.tool_rules.get(tool, {}).get("approval", False))

    def can_call_tool(self, user: User, tool: str) -> bool:
        # Default-deny: an unknown tool is never callable.
        if tool not in self.tool_rules:
            return False
        return bool(self.tool_roles(tool) & set(user.roles))

    def authorize_tool(self, user: User, tool: str) -> None:
        if not self.can_call_tool(user, tool):
            raise ToolDenied(
                f"user '{user.username}' (roles={sorted(user.roles)}) may not call tool '{tool}'"
            )
