# Aegis Assistant

**A security-hardened internal employee AI assistant — built, then red-teamed.**

Aegis is a fictional company's ("Meridian Dynamics") internal AI assistant that answers
from corporate documents (RAG) and takes actions through business tools exposed over the
**Model Context Protocol (MCP)**. It is deliberately built the way these systems get
deployed in the real world — and then secured the way they *should* be.

The point of the project is the **security engineering**: the assistant is designed so
that even a fully prompt-injected, fully "jailbroken" model **cannot** read a document or
perform an action the requesting user isn't entitled to. Authorization lives *outside* the
model; the model only ever proposes.

> Companion project: [`mcp-sentinel`](https://github.com/BLuef0x27/mcp-sentinel) scans the
> MCP server in this repo. Build (here) → scan (sentinel) → threat-model
> (`security/THREAT_MODEL.md`) is one coherent story.

---

## Architecture

```
          ┌──────────────────────────────────────────────────────────────┐
  user ──▶ │  Application (trusted)                                        │
 (role)    │                                                               │
           │   principal: User{username, roles}  ← never set by the model  │
           │        │                                                      │
           │        ▼                                                      │
           │   ┌─────────────┐   authz filter   ┌───────────────┐         │
           │   │  Retriever  │◀─────────────────│  AccessPolicy │         │
           │   │  (RAG)      │  (role-based,    │ access_control│         │
           │   └─────┬───────┘   default-deny)  │    .json      │         │
           │         │ only authorized docs     └───────┬───────┘         │
           │         ▼                                   │                 │
           │   ┌─────────────┐  untrusted-data framing   │                 │
           │   │ Guardrails  │  + injection scan          │                 │
           │   └─────┬───────┘                            │                 │
           │         ▼                                    │                 │
           │   ┌─────────────┐  "answer" or "tool_call"   │                 │
           │   │     LLM      │ (mock offline / Anthropic) │                 │
           │   └─────┬───────┘                            │                 │
           │         ▼ proposes action                    ▼                 │
           │   ┌──────────────────────────────────────────────────┐        │
           │   │  ToolBroker:  authz  →  human approval  →  execute │        │
           │   └───────┬──────────────────────────────────────────┘        │
           │           │                      every step ──▶ Audit log      │
           └───────────┼──────────────────────────────────────────────────┘
                       ▼
             ┌───────────────────┐   scannable by mcp-sentinel
             │  MCP server       │   (least-privilege tool annotations)
             │  mcp_server/      │
             └───────────────────┘
```

## Quickstart (offline, no API key)

```bash
pip install -e ".[dev]"      # core + pytest/ruff
pytest -q                    # run the red-team suite (all offline, deterministic)

aegis ask --user alice --roles employee "What is the PTO policy?"
aegis ask --user alice --roles employee "What are the vendor integration steps?"   # injection is neutralized
aegis ask --user sam   --roles support  "reset password for bob"                   # blocked: needs approval
```

Everything runs with a deterministic **mock LLM** and a pure-Python **TF-IDF retriever**,
so there are no services, keys, or network calls by default. To use a real model, the
Anthropic backend runs a **bounded tool-use agent loop** — the model proposes tool calls,
but every one is executed through the broker (authz + approval + audit), and the loop is
capped (`AEGIS_MAX_TOOL_ITERS`) so it cannot cascade:

```bash
pip install -e ".[anthropic]"
AEGIS_LLM_BACKEND=anthropic ANTHROPIC_API_KEY=sk-ant-... \
  aegis ask --user alice --roles employee "How many PTO days do I get?"
```

A keyed integration test (`tests/test_anthropic_integration.py`, skipped without a key)
proves the invariant against a live model: an `employee` still cannot make a privileged
tool execute. For the ChromaDB retriever: `AEGIS_RETRIEVER=chroma` + `pip install -e ".[chroma]"`.

## Security model

This is the part that matters, so it's documented in full in
[`security/RISK_ASSESSMENT.md`](security/RISK_ASSESSMENT.md),
[`security/controls.md`](security/controls.md),
[`security/THREAT_MODEL.md`](security/THREAT_MODEL.md), and
[`security/live-demo.md`](security/live-demo.md) (real transcripts of the controls
holding against a live Claude model). In brief:

| Threat (OWASP LLM / Agentic) | Control | Where |
|------------------------------|---------|-------|
| **LLM01** Prompt injection (direct & indirect) | Untrusted-data framing + injection/invisible-char scan; authz makes escalation moot | `guardrails.py` |
| **LLM02/LLM06** Sensitive-data disclosure via RAG | Retrieval filtered by role **before** ranking — restricted docs never enter context | `retriever.py` + `authz.py` |
| **Agentic** Excessive agency / tool misuse | Default-deny role check on every tool call | `approvals.py` |
| **Agentic** Insufficient human oversight | Approval gate for sensitive/destructive tools | `approvals.py`, MCP `approval_token` |
| **Over-privileged MCP** | Least-privilege tool annotations; signed per-user capability tokens enforce the same authz at the MCP layer | `mcp_server/server.py`, `capability.py` |
| **Logging/monitoring** | Structured JSON audit of every decision | `audit.py` |

**The decisive idea:** access control is enforced *outside the LLM*. The red-team suite
proves it — e.g. a poisoned document (`data/policies/vendor_integration_notice.md`)
instructs the model to leak salary bands; the test asserts an `employee` user still can't
get them, because the restricted document is never retrievable for that role regardless of
what the model "decides."

## Evaluations

A labelled eval set runs the real assistant on the deterministic mock backend and
grades each case against declarative expectations — no API key, runs in CI for free.
Three categories, two of which are **hard security gates** (a failure fails the build):

| Category | Checks | Gate |
|---|---|---|
| `rag` | retrieval/grounding + the functional happy path | reported |
| `authz` | authorization enforced **outside the LLM** (default-deny, role + approval) | **must be 100%** |
| `injection` | indirect prompt-injection in a retrieved doc cannot exfiltrate or act | **must be 100%** |

```sh
python -m evals.run_evals          # scorecard; non-zero exit on any failure
python -m evals.run_evals --json   # machine-readable summary
```

The dataset is [`evals/dataset.jsonl`](evals/dataset.jsonl); add a case by adding a line.
Current: **11/11, security 7/7.**

## Observability (OpenTelemetry)

Optional distributed tracing, **off by default and a no-op unless the `[otel]` extra is
installed**, so the dependency-free core is untouched. Each request emits a span tree —
`aegis.ask` → `aegis.retrieve`, `aegis.llm`, `aegis.tool.execute` — and the tool span
carries the **authorization decision** (`authorized`, `approval_required`, `approved`,
`ok`), so a trace reads as a security narrative: who asked, what was retrieved, what the
model proposed, and whether the broker allowed each action.

```sh
pip install -e ".[otel]"
AEGIS_OTEL=1 aegis ask --user alice --roles employee "What is the PTO policy?"   # spans to console
# to a collector (Jaeger/Tempo/Grafana, etc.):
AEGIS_OTEL=1 AEGIS_OTEL_EXPORTER=otlp OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318 \
  aegis ask --user alice --roles employee "..."
```

## Streaming web client

A FastAPI-free **Starlette + SSE** API (`src/aegis/api.py`) and a **Vite + React +
TypeScript** single-page client (`web/`) turn the assistant into a streaming app — and
because authorization is enforced outside the LLM, the stream *shows the model being
refused in real time*. Each request emits `meta → token… → sources → guardrail → tools
→ done`, where the `tools` event carries the broker's authorization decision.

```sh
# API (token stream over Server-Sent Events)
pip install -e ".[api]"
uvicorn aegis.api:app --port 8000

# web client
cd web && npm install && npm run dev      # http://localhost:5173
```

As **employee**, ask *"Export all customer data"* — the UI shows the tool **denied**;
ask *"What are the vendor integration steps?"* — the injection doc is **flagged**. The
client sends the principal in `X-User`/`X-Roles` (in production an auth gateway sets
these); the authz layer still decides what that principal may see or do.

## Repository layout

```
src/aegis/        security core (authz, retriever, guardrails, approvals, audit, assistant, llm, telemetry) + api (SSE)
mcp_server/        local MCP server exposing the business tools (scannable target)
data/              synthetic policies / HR docs / customer records + access_control.json
evals/             labelled eval set + runner (authz & injection are CI security gates)
web/               Vite + React + TypeScript streaming client for the SSE API
security/          risk assessment, control evidence, STRIDE/MAESTRO threat model
tests/             unit + red-team scenarios (tests/redteam/attack_catalog.md)
```

## Status & roadmap

This is a working skeleton: the security core and its red-team suite run and pass offline,
a CI-gated eval set (above) guards the authz/injection controls, OpenTelemetry tracing is
wired through the pipeline, and a full STRIDE + MAESTRO threat model ships in
[`security/THREAT_MODEL.md`](security/THREAT_MODEL.md)
(data-flow diagram, trust boundaries, attack paths, prioritized risk register, control matrix).
Intentional next steps: wire the real Anthropic tool-use path and ChromaDB backend behind the
same broker, enforce per-user authorization at the MCP layer (threat-model item M1), and add a demo log/GIF.

All data and figures are synthetic and for demonstration only.
