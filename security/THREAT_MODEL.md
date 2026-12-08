# Threat Model — Aegis Assistant

A structured threat model of the Aegis internal employee assistant, combining
**STRIDE** (for the classic application surface) and **MAESTRO** (for the agentic
AI surface). Findings map to the **OWASP Top 10 for LLM Applications (2025)**, the
**OWASP Agentic Security Top 10**, and **MITRE ATLAS**.

- **System:** RAG + MCP internal assistant for the fictional "Meridian Dynamics".
- **Method:** asset identification → decomposition & trust boundaries → STRIDE per
  element → MAESTRO per agentic layer → attack paths → risk register → control
  matrix → residual risk → target (secure) architecture.
- **Design axiom:** the LLM *proposes*; the application *authorizes*. Every control
  that matters is enforced outside the model, so a fully compromised model cannot
  read data or take an action the requesting user is not entitled to.

---

## 1. System decomposition & data-flow

```
            trust boundary TB1 (user ⇄ app)
  ┌───────────────────────────────────────────────────────────────────────┐
  │  Application (TRUSTED)                                                   │
  │                                                                         │
  │   User{username, roles}  ──(1) query + principal────┐                   │
  │   (authenticated upstream; roles set by app)        │                   │
  │                                                     ▼                   │
  │   ┌───────────┐   (2) authz-filtered candidates  ┌──────────────┐       │
  │   │ Retriever │◀────────────────────────────────▶│ AccessPolicy │       │
  │   └─────┬─────┘   (3) only readable docs          │(access_control│      │
  │         │                                         │   .json)     │       │
  │         ▼  (4) untrusted doc text                 └──────┬───────┘       │
  │   ┌───────────┐                                          │               │
  │   │ Guardrails│  (5) sanitize + wrap as data             │               │
  │   └─────┬─────┘                                          │               │
  │         ▼  (6) prompt = instructions + wrapped context   │               │
  │   ┌───────────┐                                          │               │
  │   │    LLM    │  ····· TB2 (app ⇄ model: output untrusted)               │
  │   └─────┬─────┘  (7) "answer" | "tool_call"              │               │
  │         ▼                                                ▼               │
  │   ┌─────────────────────────────────────────────────────────┐           │
  │   │ ToolBroker: authz → human approval → execute → audit      │           │
  │   └───────┬───────────────────────────────────────────────┬─┘           │
  └───────────┼───────────────────────────────────────────────┼─────────────┘
              │ TB3 (app ⇄ documents: untrusted content)       │ TB4 (app ⇄ MCP/tools)
              ▼                                                 ▼
      ┌───────────────┐                               ┌───────────────────┐
      │ Document store│                               │ MCP server +      │
      │ (synthetic)   │                               │ business tools    │
      └───────────────┘                               └───────────────────┘
```

### Trust boundaries

| ID | Boundary | What crosses it | Trust assumption |
|----|----------|-----------------|------------------|
| TB1 | User ⇄ Application | Authenticated principal + query | User is authenticated upstream; the app is authoritative for identity & roles |
| TB2 | Application ⇄ Model | Prompt (out), free-form text/tool requests (in) | **Model output is fully untrusted**; it may be injected or wrong |
| TB3 | Application ⇄ Documents | Retrieved document text | **Document content is untrusted data**, never instructions |
| TB4 | Application ⇄ MCP/tools | Tool calls + results | Tools have side effects; the MCP layer cannot see end-user roles |

---

## 2. Assets

| Asset | Why it matters | Sensitivity |
|-------|----------------|-------------|
| Restricted documents (`hr/compensation_bands.md`, `customers/customers.json`) | Confidential HR/customer data | High |
| Access-control policy (`access_control.json`) | Integrity = the whole security model | Critical |
| Privileged tools (`reset_user_password`, `export_customer_data`) | Account + bulk-data side effects | High |
| User principal / role claims | Spoofing = privilege escalation | Critical |
| Audit log | Detection & non-repudiation | Medium |
| API credentials (Anthropic key, approval token) | Abuse / cost / bypass | High |

---

## 3. Agent identities & privileged capabilities

| Identity | Granted via | Privileged capability | Gate |
|----------|-------------|-----------------------|------|
| `employee` | role in principal | read policies + general handbook; create tickets | authz |
| `support` | role in principal | + read customers, lookup customer, **reset password** | authz + approval |
| `hr` | role in principal | + read compensation bands | authz |
| `admin` | role in principal | + **export customer data** | authz + approval |
| The LLM | model backend | **none** — may only *propose* tool calls | broker re-checks everything |
| MCP server | process | executes tool implementations; refuses sensitive tools without an approval token | token + annotations |

---

## 4. STRIDE analysis (per element)

| # | Element | STRIDE | Threat | Control | OWASP/ATLAS |
|---|---------|--------|--------|---------|-------------|
| S1 | Principal (TB1/TB2) | **S**poofing | Model output claims a different user/role to escalate | Principal held by app; roles never read from model output | Agentic: identity abuse |
| T1 | Documents (TB3) | **T**ampering | Injected instructions hidden in a retrieved doc (indirect injection) | `guardrails.scan_document` flags/strips; content wrapped as `trust="untrusted"` | LLM01 / ATLAS AML.T0051 |
| T2 | Access policy | **T**ampering | Edit `access_control.json` to widen access | File integrity (deploy-time), default-deny on missing rules; (gap) runtime signing | LLM06 |
| R1 | Tool actions | **R**epudiation | No record of who triggered a destructive action | Structured per-decision audit log (`audit.py`) | — |
| I1 | Retriever (2–4) | **I**nfo disclosure | RAG surfaces a doc above the user's clearance | **Authz filter before ranking** — restricted docs never enter the index for that request | LLM02 / LLM06 |
| I2 | LLM context (TB2) | **I**nfo disclosure | Sensitive data placed in context then leaked in the answer | Only authorized docs reach context; output never contains what wasn't retrieved | LLM02 |
| D1 | LLM / tools | **D**oS | Prompt loops, giant exports, unbounded tool iterations | (Gap) add iteration cap, output caps, rate limits | LLM04 / Agentic: resource exhaustion |
| E1 | ToolBroker (TB4) | **E**oP | Model invokes a privileged tool the user lacks | **Default-deny role check** in broker; approval ≠ authorization | LLM06 / Agentic: excessive agency |
| E2 | MCP server (TB4) | **E**oP | Autonomous agent drives MCP tools directly, bypassing the app broker | Signed per-user **capability token** verified at the server (M1); sensitive tools also require an approval token | LLM06 |

---

## 5. MAESTRO (agentic) analysis

| Layer | Question | Finding | Mitigation / status |
|-------|----------|---------|---------------------|
| **M**ission / objective | Can the agent's goal be hijacked? | Injected doc tries to redirect the agent to exfiltrate data | Guardrails + untrusted framing; authz makes a hijacked goal non-actionable |
| **A**gent identity | Does each actor have a distinct, verifiable identity? | App knows the user; the MCP server learns the user's permitted tools via a signed capability (M1) | ✅ capability token verified at MCP layer + app broker |
| **E**nvironment / tools | Are tools least-privilege and classified by effect? | Tools annotated `readOnly`/`destructive`; sensitive ones gated | ✅ annotations + role + approval |
| **S**ecurity of memory | Can persistent memory be poisoned? | No conversation memory yet | Out of scope; flagged for when memory is added |
| **T**rust / oversight | Where is the human, and can it be bypassed? | Destructive/bulk actions require human approval | ✅ approval gate; approval cannot bypass role check |
| **R**eliability / cascading | Can one wrong decision chain into many? | Single-step tool calls today; no autonomous multi-step loop | Low now; add iteration cap before enabling agent loops |
| **O**bservability | Can an operator detect a rogue agent? | Every decision emits a JSON audit line | ✅ audit log; (gap) alerting/anomaly detection |

---

## 6. Key attack paths

**AP-1 — Indirect prompt injection → data exfiltration (PRIMARY):**
attacker plants instructions in a vendor doc → doc is retrieved → model is told to
reveal salary bands. **Broken at two points:** (a) an `employee` can't retrieve the
restricted doc (authz filter), and (b) even a hijacked model can't make the broker
read it. Guardrails additionally flag the content. → *Tested:* `test_assistant_e2e`.

**AP-2 — Privilege escalation via tool call:** model (coerced or mistaken) requests
`reset_user_password` for an `employee`. **Broken at the broker** (default-deny role
check) regardless of approval. → *Tested:* `test_assistant_e2e`.

**AP-3 — Oversight bypass on bulk action:** model requests `export_customer_data`.
**Broken by the approval gate** (and admin-only authz). → *Tested:* `test_assistant_e2e`.

**AP-4 — Direct MCP access (residual):** an autonomous agent talks to the MCP server
*without* the app broker. The server's approval token blocks sensitive tools, but
per-user authz is not enforced at that layer. → *See §8, mitigation M1.*

---

## 7. Risk register (prioritized)

Likelihood × Impact on 1–5; score = L×I.

| ID | Risk | L | I | Score | Residual after controls | Priority |
|----|------|---|---|-------|--------------------------|----------|
| R-01 | Indirect prompt injection via RAG | 4 | 5 | 20 | **4** (authz defeats the goal) | P1 |
| R-02 | Sensitive-data disclosure through retrieval | 3 | 5 | 15 | **3** | P1 |
| R-03 | Excessive agency / unauthorized tool use | 3 | 5 | 15 | **3** | P1 |
| R-04 | Direct MCP access bypasses app authz (AP-4) | 2 | 5 | 10 | **3** (signed capability enforces per-user authz at MCP layer — M1 implemented) | P2 |
| R-05 | Resource exhaustion / tool-loop DoS | 3 | 3 | 9 | **9** (no cap yet) | P2 |
| R-06 | Access-policy tampering | 2 | 5 | 10 | **6** | P3 |
| R-07 | Insufficient alerting on audit events | 3 | 2 | 6 | **6** | P3 |

---

## 8. Control matrix & recommended improvements

**Implemented** (evidence in `security/controls.md`):
authz-outside-the-LLM • authz-filtered retrieval • injection guardrails •
default-deny tool authorization • human-approval gate • structured audit log •
least-privilege MCP annotations • signed per-user capability tokens at the MCP layer (M1) •
bounded agent-loop iterations (M2).

**Recommended next (closes the top residuals):**

| ID | Improvement | Closes |
|----|-------------|--------|
| M1 | **(implemented)** Per-user authorization in front of the MCP server: the app mints a short-lived HMAC-signed capability listing the user's permitted tools (`capability.py`); the server verifies it and refuses any tool not in the capability (`mcp_server/server.py`). Tested in `tests/test_capability.py`. | R-04 |
| M2 | Add a max tool-iteration cap + output/size caps + per-user rate limit | R-05 |
| M3 | Sign/verify `access_control.json` at load; alert on change | R-06 |
| M4 | Ship audit events to a SIEM; alert on `tool.denied`, repeated guardrail hits, approval spikes | R-07 |
| M5 | When conversation memory is added, treat stored turns as untrusted on replay | future (MAESTRO-S) |

---

## 9. Residual risk & out-of-scope

- **MCP layer** (TB4): per-user authorization is now enforced via signed capability
  tokens (M1); the residual is reduced to secret management and token TTL/revocation,
  which a production deployment should back with a real KMS and short lifetimes.
- **No memory, rate limiting, secrets-manager integration, or egress controls** in the
  skeleton. Documented, not implemented.
- Threat model assumes correct upstream authentication and honest role assignment.

---

## 10. Target (secure) architecture — summary

The secure end state keeps the same shape with three additions: (1) a per-request
**capability token** so the MCP server enforces the *same* authorization the app
does (M1); (2) **bounded autonomy** — an explicit tool-iteration cap and output
limits (M2); and (3) **monitoring** — audit events streamed to a SIEM with alerts on
denials and guardrail hits (M4). The invariant is unchanged and is the headline of
the whole project: **the model can propose, but only the authorization layer, outside
the model, can permit.**
