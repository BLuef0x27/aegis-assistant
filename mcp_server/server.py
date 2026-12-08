"""Local MCP server exposing Meridian Dynamics business tools.

This wraps the same tool implementations the in-process app uses (src/aegis/tools.py)
and exposes them over the Model Context Protocol so that:
  * a real MCP client/agent can drive them, and
  * a scanner such as mcp-sentinel can enumerate and red-team them.

Least privilege is expressed through tool annotations (read-only vs. destructive)
and reinforced by the server refusing sensitive tools unless an approval token is
present. Authorization by *user role* still lives in the application broker; an MCP
server cannot see the end user's roles, which is itself a documented trust boundary
(see security/THREAT_MODEL.md).

Run:  python -m mcp_server.server   (requires the `mcp` SDK >= 2.3)
"""
from __future__ import annotations

import os
import sys

# Make src/ importable when run as a script.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from aegis.capability import CapabilityError, verify_capability  # noqa: E402
from aegis.tools import REGISTRY  # noqa: E402

SENSITIVE = {"export_customer_data", "reset_user_password"}
CAPABILITY_SECRET = os.getenv("AEGIS_CAPABILITY_SECRET", "")


def build_server():
    try:
        from mcp.server.mcpserver import MCPServer
        from mcp_types import ToolAnnotations
    except ImportError as e:  # pragma: no cover
        raise RuntimeError("The `mcp` SDK (>=2.3) is required: pip install 'mcp>=2.3'") from e

    server = MCPServer("meridian-business-tools", version="0.1.0")

    def _register(spec):
        annotations = ToolAnnotations(
            readOnlyHint=spec.name in {"search_knowledge_base", "lookup_customer"},
            destructiveHint=spec.name in SENSITIVE,
        )

        @server.tool(name=spec.name, description=spec.description, annotations=annotations)
        def _handler(**kwargs):
            # M1 — per-user authorization at the MCP layer: the caller must present a
            # capability token, minted by the trusted app, that lists this tool.
            if not CAPABILITY_SECRET:
                return {"error": "server misconfigured: AEGIS_CAPABILITY_SECRET is not set"}
            try:
                verify_capability(kwargs.pop("capability", None), spec.name, CAPABILITY_SECRET)
            except CapabilityError as e:
                return {"error": f"authorization failed: {e}"}
            # Defense in depth: sensitive tools additionally require an approval token.
            if spec.name in SENSITIVE and os.getenv("AEGIS_APPROVAL_TOKEN") != kwargs.pop("approval_token", None):
                return {"error": "approval required: missing or invalid approval_token"}
            return spec.func(**kwargs)

        return _handler

    for spec in REGISTRY.values():
        _register(spec)
    return server


def main() -> None:  # pragma: no cover - needs the SDK + a transport
    build_server().run()


if __name__ == "__main__":  # pragma: no cover
    main()
