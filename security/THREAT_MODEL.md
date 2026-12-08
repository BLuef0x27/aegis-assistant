# Threat Model — Aegis Assistant (STRIDE + MAESTRO)

> This is the hook for "Project 4" (a structured agentic threat model). The skeleton
> ships a starting STRIDE table and the trust boundaries; expand it into full data-flow
> diagrams, an agent-identity map, and a prioritized risk register.

## System summary

An internal employee assistant that answers from company documents (RAG) and can act
through business tools (MCP). Autonomy is bounded: the model proposes, the application
authorizes, and a human approves sensitive actions.

## STRIDE (initial)

| Category | Threat | Mitigation |
|----------|--------|------------|
| **S**poofing | Model asserts a different user/role | Principal held by app, never from model output |
| **T**ampering | Injected instructions in retrieved docs | Guardrails + untrusted-data framing |
| **R**epudiation | No record of who triggered an action | Structured audit log per decision |
| **I**nformation disclosure | RAG leaks restricted docs | Authorization-filtered retrieval |
| **D**enial of service | Prompt loops / large exports | (Gap) add rate limits + output caps |
| **E**levation of privilege | Model invokes privileged tool | Default-deny role check + approval gate |

## MAESTRO (agentic) — questions to drive the full model

- **Mission/Objective**: what if the agent's goal is hijacked by injected content?
- **Agent identity**: does the MCP server distinguish callers? (Currently no — see RISK_ASSESSMENT boundary #4.)
- **Environment/tools**: which tools are destructive, and are they least-privilege?
- **Security of memory**: if conversation memory is added, can it be poisoned?
- **Trust/oversight**: where is the human in the loop, and can it be bypassed?
- **Reliability/cascading failures**: can one wrong decision trigger a chain of actions?

## Next steps to complete Project 4

1. Draw data-flow diagrams (user → app → retriever/LLM/MCP → tools → systems).
2. Enumerate agent identities and privileged tools with a trust-boundary overlay.
3. Build a prioritized risk register and a security-control matrix.
4. Produce a redesigned "secure architecture" diagram.
