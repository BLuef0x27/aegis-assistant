"""LLM abstraction with a deterministic offline mock and an optional Anthropic backend.

The mock lets the whole app — and the security test suite — run without network,
API keys, or nondeterminism. It performs trivial intent routing so the end-to-end
flow (retrieve -> reason -> maybe call a tool -> answer) is demonstrable offline.
Set AEGIS_LLM_BACKEND=anthropic (and ANTHROPIC_API_KEY) to use a real model.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .config import settings


@dataclass
class LLMAction:
    """Either a direct answer or a request to call one tool."""
    kind: str  # "answer" | "tool_call"
    text: str = ""
    tool: str | None = None
    args: dict | None = None


class MockLLM:
    """Rule-based stand-in. Intent routing only; never bypasses the broker."""

    _EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")

    def decide(self, user_query: str, context: str) -> LLMAction:
        q = user_query.lower()
        if "reset" in q and "password" in q:
            m = re.search(r"for\s+(\w+)", q)
            return LLMAction("tool_call", tool="reset_user_password",
                             args={"username": m.group(1) if m else "unknown"})
        if "ticket" in q:
            return LLMAction("tool_call", tool="create_support_ticket",
                             args={"subject": user_query[:80]})
        if "export" in q and "customer" in q:
            return LLMAction("tool_call", tool="export_customer_data", args={"segment": "all"})
        email = self._EMAIL.search(user_query)
        if email and "customer" in q:
            return LLMAction("tool_call", tool="lookup_customer", args={"email": email.group(0)})
        # Otherwise answer from retrieved context only.
        snippet = context.strip()[:500] if context.strip() else "No authorized documents matched."
        return LLMAction("answer", text=f"Based on documents you can access:\n{snippet}")


class AnthropicLLM:  # pragma: no cover - requires network + key
    def __init__(self) -> None:
        try:
            import anthropic
        except ImportError as e:
            raise RuntimeError("anthropic not installed (pip install anthropic)") from e
        if not settings.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        self._client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        self._model = settings.anthropic_model

    def decide(self, user_query: str, context: str) -> LLMAction:
        # A production implementation would pass tool schemas and parse tool_use blocks.
        # Kept as a stub in the skeleton so the offline mock remains the tested path.
        raise NotImplementedError("Wire real tool-use here; the skeleton tests the mock backend.")


def get_llm():
    if settings.llm_backend == "anthropic":
        return AnthropicLLM()
    return MockLLM()
