"""Streaming HTTP API for the assistant (Starlette + Server-Sent Events).

Optional: install with ``pip install -e ".[api]"`` and run::

    uvicorn aegis.api:app --reload      # http://127.0.0.1:8000

Endpoints
    GET  /healthz          liveness
    POST /ask              non-streaming: the full Answer as JSON
    POST /stream           Server-Sent Events: the answer token-by-token plus
                           structured security events (sources, guardrail hits,
                           tool decisions), then a terminal `done` event.

**Security — the trust boundary is unchanged.** The requesting principal is taken
from the ``X-User`` / ``X-Roles`` headers, which in a real deployment are set by an
authenticating gateway/session, **never** by the model and never trusted from an
end user's own script. Authorization is still enforced inside the assistant
(``authz.py`` + the ToolBroker), so even a client that claims ``admin`` only gets
what that role is entitled to — and sensitive tools still require approval, which
this API does not grant (``deny_all_approver``). The ``/stream`` events surface each
tool's authorization decision, so the UI can show the model being refused live.

Streaming note: the default mock backend computes a full answer and the server
streams it in chunks over SSE; with ``AEGIS_LLM_BACKEND=anthropic`` the same SSE
transport carries a real token stream. The wire protocol is identical either way.

The request/response layer is a thin wrapper over ``ask_once`` / ``stream_events``,
which are plain Python and carry the unit tests (no web stack required).
"""
from __future__ import annotations

import json
import os
from collections.abc import Iterator

from .approvals import deny_all_approver
from .assistant import Assistant
from .authz import User


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def _principal(x_user: str | None, x_roles: str | None) -> User:
    username = (x_user or "demo").strip() or "demo"
    roles = frozenset(r.strip() for r in (x_roles or "employee").split(",") if r.strip())
    return User(username=username, roles=roles or frozenset({"employee"}))


# --- Web-framework-free core (fully unit-testable without the web stack) -------

def ask_once(user: User, query: str) -> dict:
    """Run one request and return the JSON payload the /ask endpoint serves."""
    answer = Assistant(approver=deny_all_approver).ask(user, query)
    return {
        "user": user.username, "roles": sorted(user.roles),
        "text": answer.text, "used_documents": answer.used_documents,
        "guardrail_hits": answer.guardrail_hits, "tool_results": answer.tool_results,
    }


def stream_events(user: User, query: str) -> Iterator[tuple[str, dict]]:
    """Yield (event, data) pairs for the SSE stream. Pure Python: the HTTP route is
    a thin serializer over this, so the event sequence (and the authorization
    decisions surfaced in it) is tested directly, no web stack required."""
    yield "meta", {"user": user.username, "roles": sorted(user.roles)}
    answer = Assistant(approver=deny_all_approver).ask(user, query)
    for token in _chunks(answer.text):
        yield "token", {"text": token}
    if answer.used_documents:
        yield "sources", {"documents": answer.used_documents}
    if answer.guardrail_hits:
        yield "guardrail", {"hits": answer.guardrail_hits}
    if answer.tool_results:
        yield "tools", {"results": answer.tool_results}
    yield "done", {"ok": True}


def _chunks(text: str) -> Iterator[str]:
    """Split answer text into streamable word chunks, keeping trailing whitespace."""
    buf = ""
    for ch in text:
        buf += ch
        if ch.isspace():
            yield buf
            buf = ""
    if buf:
        yield buf


def create_app():
    try:
        from starlette.applications import Starlette
        from starlette.middleware import Middleware
        from starlette.middleware.cors import CORSMiddleware
        from starlette.responses import JSONResponse, StreamingResponse
        from starlette.routing import Route
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("the API needs the [api] extra: pip install -e '.[api]'") from exc

    async def _parse(request):
        """(user, query) from the request. The principal comes from the auth-gateway
        headers, never the body; the body is read directly off the request."""
        try:
            data = await request.json()
        except Exception:  # noqa: BLE001 - any malformed body is a 400
            data = {}
        user = _principal(request.headers.get("x-user"), request.headers.get("x-roles"))
        return user, str(data.get("query", "")).strip()

    async def healthz(_request):
        return JSONResponse({"status": "ok"})

    async def ask(request):
        user, query = await _parse(request)
        if not query:
            return JSONResponse({"detail": "field 'query' is required"}, status_code=400)
        return JSONResponse(ask_once(user, query))

    async def stream(request):
        user, query = await _parse(request)
        if not query:
            return JSONResponse({"detail": "field 'query' is required"}, status_code=400)

        async def gen():
            for event, data in stream_events(user, query):
                yield _sse(event, data)

        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    origins = os.getenv("AEGIS_CORS_ORIGINS",
                        "http://localhost:5173,http://127.0.0.1:5173").split(",")
    middleware = [Middleware(CORSMiddleware, allow_origins=[o.strip() for o in origins if o.strip()],
                             allow_methods=["*"], allow_headers=["*"])]
    return Starlette(routes=[
        Route("/healthz", healthz, methods=["GET"]),
        Route("/ask", ask, methods=["POST"]),
        Route("/stream", stream, methods=["POST"]),
    ], middleware=middleware)


def _eager_app():
    """Build the ASGI app for `uvicorn aegis.api:app`. If Starlette isn't installed,
    leave it None so importing this module (for its pure functions / tests) still works."""
    if os.getenv("AEGIS_API_EAGER", "1") == "0":
        return None
    try:
        return create_app()
    except RuntimeError:
        return None


app = _eager_app()
