"""Signed per-request capability tokens — authorization at the MCP boundary (M1).

Threat-model residual R-04: the MCP server cannot see the end user's roles, so an
autonomous agent driving the MCP server directly could bypass the application's
authorization. This closes that gap: the trusted application mints a short-lived,
HMAC-signed capability that enumerates exactly which tools the requesting user may
call. The MCP server verifies the signature and expiry and refuses any tool not in
the capability — enforcing the *same* per-user authorization at the MCP layer without
the server needing to know anything about roles.

Pure stdlib (hmac/hashlib/base64/json/time); no third-party dependencies.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

from .authz import AccessPolicy, User


class CapabilityError(Exception):
    """Raised when a capability token is missing, malformed, forged, expired, or insufficient."""


def _b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64u_decode(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _sign(body: str, secret: str) -> str:
    return _b64u(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())


def mint_capability(user: User, policy: AccessPolicy, secret: str, ttl: int = 300,
                    now: float | None = None) -> str:
    """Mint a signed token listing the tools `user` is authorized to call (per `policy`)."""
    if not secret:
        raise CapabilityError("refusing to mint with an empty signing secret")
    now = time.time() if now is None else now
    allowed = sorted(t for t in policy.tool_rules if policy.can_call_tool(user, t))
    payload = {"sub": user.username, "tools": allowed, "exp": int(now + ttl)}
    body = _b64u(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
    return f"{body}.{_sign(body, secret)}"


def verify_capability(token: str, tool: str, secret: str, now: float | None = None) -> dict:
    """Verify signature + expiry and that `tool` is permitted. Returns the payload or raises."""
    if not secret:
        raise CapabilityError("server has no signing secret configured")
    if not token or "." not in token:
        raise CapabilityError("missing or malformed capability token")
    body, sig = token.split(".", 1)
    if not hmac.compare_digest(sig, _sign(body, secret)):
        raise CapabilityError("invalid capability signature")
    try:
        payload = json.loads(_b64u_decode(body))
    except (ValueError, json.JSONDecodeError) as e:
        raise CapabilityError("corrupt capability payload") from e
    now = time.time() if now is None else now
    if now > payload.get("exp", 0):
        raise CapabilityError("capability token expired")
    if tool not in payload.get("tools", []):
        raise CapabilityError(f"tool '{tool}' not permitted for '{payload.get('sub')}'")
    return payload
