# Security Risk Assessment — Aegis Assistant

Scope: the internal employee AI assistant (LLM + RAG + MCP tools) for the fictional
Meridian Dynamics. Framework references: OWASP Top 10 for LLM Applications (2025),
OWASP Agentic Top 10, MITRE ATLAS.

## Trust boundaries

1. **User ⇄ Application** — the user is authenticated upstream; the app holds the
   principal (`User`) and its roles. The model never sees or sets roles.
2. **Application ⇄ Model** — everything the model returns is untrusted. The model
   may *request* actions; it may not *authorize* them.
3. **Application ⇄ Documents** — retrieved documents are untrusted data and may
   contain injected instructions (indirect prompt injection).
4. **Application ⇄ MCP server/tools** — tools can have side effects; sensitive tools
   are gated by role + human approval.

## Key risks and controls

| Risk | OWASP | Likelihood | Impact | Control (where) | Residual |
|------|-------|-----------|--------|-----------------|----------|
| Indirect prompt injection via RAG content | LLM01 | High | High | Guardrail scan + untrusted-data wrapping (`guardrails.py`); authz makes escalation moot (`authz.py`) | Low–Med |
| Sensitive-data disclosure (salary/customer) | LLM02/LLM06 | Med | High | Authorization-filtered retrieval before ranking (`retriever.py`) | Low |
| Excessive agency / unauthorized tool use | Agentic | Med | High | Default-deny role check in broker (`approvals.py`) | Low |
| Destructive action without oversight | Agentic | Med | High | Human-approval gate for sensitive tools (`approvals.py`, MCP `approval_token`) | Low |
| Over-privileged MCP server | LLM06 | Med | Med | Least-privilege tool annotations; server refuses sensitive tools without token (`mcp_server/server.py`) | Med |
| Insufficient logging | — | Med | Med | Structured per-decision audit log (`audit.py`) | Low |

## Known residual risks / out of scope for the skeleton

- The MCP server cannot see end-user roles (boundary #4). Per-user authorization is
  therefore enforced in the application broker, not the MCP layer. If tools were
  driven by an autonomous agent *through* MCP without the app broker, role checks
  would need to move into (or in front of) the server. **Documented, not yet solved.**
- The `AnthropicLLM` and ChromaDB backends are stubs; the tested path is the offline
  mock. Real tool-use parsing must re-apply the same broker before executing.
- No rate limiting, no secrets management integration, no network egress controls.

See `security/controls.md` for implemented-control evidence and `THREAT_MODEL.md`
for the structured (STRIDE/MAESTRO) model.
