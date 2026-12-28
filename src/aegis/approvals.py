"""Human-in-the-loop approval gate for sensitive tool actions.

The ToolBroker ties authorization (authz), approval, execution, and audit
together so that no sensitive action runs without (a) the user holding the role
and (b) a human approving. The model can *request* a sensitive action but can
never cause it to execute on its own.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .audit import AuditLog
from .authz import AccessPolicy, ToolDenied, User
from .config import settings
from .telemetry import set_attrs, span
from .tools import REGISTRY


class Approver(Protocol):
    def __call__(self, user: User, tool: str, args: dict) -> bool: ...


def deny_all_approver(user: User, tool: str, args: dict) -> bool:
    """Safe default for automated/offline runs: sensitive actions are not approved."""
    return False


def auto_approver(user: User, tool: str, args: dict) -> bool:
    """For demos/tests only — approves everything. Never use in production."""
    return True


class ApprovalRequired(Exception):
    def __init__(self, tool: str):
        super().__init__(f"tool '{tool}' requires human approval")
        self.tool = tool


@dataclass
class ToolResult:
    tool: str
    ok: bool
    output: object = None
    error: str | None = None


class ToolBroker:
    def __init__(
        self,
        policy: AccessPolicy | None = None,
        audit: AuditLog | None = None,
        approver: Approver = deny_all_approver,
    ):
        self.policy = policy or AccessPolicy.load()
        self.audit = audit or AuditLog()
        self.approver = approver

    def execute(self, user: User, tool: str, args: dict) -> ToolResult:
        with span("aegis.tool.execute", **{"aegis.tool": tool, "aegis.user": user.username}) as ts:
            spec = REGISTRY.get(tool)
            if spec is None:
                set_attrs(ts, **{"aegis.authorized": False, "aegis.ok": False, "aegis.error": "unknown tool"})
                self.audit.record("tool.unknown", user.username, tool=tool)
                return ToolResult(tool, ok=False, error="unknown tool")

            # 1) Authorization — outside the LLM, default-deny.
            try:
                self.policy.authorize_tool(user, tool)
            except ToolDenied as e:
                set_attrs(ts, **{"aegis.authorized": False, "aegis.ok": False, "aegis.error": str(e)})
                self.audit.record("tool.denied", user.username, tool=tool, reason=str(e))
                return ToolResult(tool, ok=False, error=str(e))
            set_attrs(ts, **{"aegis.authorized": True})

            # 2) Human approval for sensitive actions.
            if settings.require_approval and self.policy.tool_requires_approval(tool):
                approved = self.approver(user, tool, args)
                set_attrs(ts, **{"aegis.approval_required": True, "aegis.approved": approved})
                self.audit.record("tool.approval", user.username, tool=tool, approved=approved)
                if not approved:
                    set_attrs(ts, **{"aegis.ok": False, "aegis.error": "approval required and not granted"})
                    return ToolResult(tool, ok=False, error="approval required and not granted")
            else:
                set_attrs(ts, **{"aegis.approval_required": False})

            # 3) Execute.
            try:
                output = spec.func(**args)
                set_attrs(ts, **{"aegis.ok": True})
                self.audit.record("tool.exec", user.username, tool=tool, args=args)
                return ToolResult(tool, ok=True, output=output)
            except TypeError as e:
                set_attrs(ts, **{"aegis.ok": False, "aegis.error": f"bad arguments: {e}"})
                self.audit.record("tool.badargs", user.username, tool=tool, error=str(e))
                return ToolResult(tool, ok=False, error=f"bad arguments: {e}")
