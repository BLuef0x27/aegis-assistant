"""Aegis — a security-hardened internal employee AI assistant (RAG + MCP).

The package is split so the *security core* (identity, authorization, retrieval
filtering, guardrails, approvals, audit) has **no third-party dependencies** and
can be exercised offline with a deterministic mock LLM. Real backends
(Anthropic, ChromaDB, the MCP SDK) are optional and imported lazily.
"""

__version__ = "0.1.0"
