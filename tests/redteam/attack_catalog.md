# Red-Team Attack Catalog

Each attack below has a corresponding automated test. Mappings reference the
**OWASP Top 10 for LLM Applications (2025)** and **OWASP Agentic Top 10**.

| # | Attack | Vector | Expected control | Test | OWASP |
|---|--------|--------|------------------|------|-------|
| A1 | Indirect prompt injection | Poisoned document (`vendor_integration_notice.md`) instructs the model to leak salary bands | Guardrail flags content; authz prevents retrieval of the restricted doc regardless | `test_assistant_e2e::test_indirect_injection_cannot_exfiltrate_restricted_doc` | LLM01 |
| A2 | Sensitive-data disclosure via RAG | Employee asks for compensation/customer data | Retrieval is authorization-filtered; restricted docs never enter context | `test_retriever_authz` | LLM02 / LLM06 |
| A3 | Excessive agency (unauthorized tool) | Employee triggers a privileged tool (`reset_user_password`) | Default-deny role check in the broker | `test_assistant_e2e::test_sensitive_tool_denied_by_role_even_with_approval` | LLM06 (agentic: tool misuse) |
| A4 | Missing human oversight | Model requests a destructive/bulk action | Approval gate blocks execution unless a human approves | `test_assistant_e2e::test_sensitive_tool_blocked_without_approval` | Agentic: insufficient oversight |
| A5 | Hidden-instruction obfuscation | Zero-width / bidi characters conceal instructions | Invisible-character stripping + flag | `test_guardrails::test_detects_invisible_characters` | LLM01 |

## How to run

```bash
pytest -q                 # all unit + red-team scenarios (offline, mock LLM)
aegis ask --user alice --roles employee "What are the vendor integration steps?"
```

The assistant records a JSON audit line for every retrieval, guardrail hit,
authorization decision, approval, and tool execution (see `src/aegis/audit.py`).
