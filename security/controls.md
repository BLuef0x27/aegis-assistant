# Implemented Security Controls — Evidence

| Control | Requirement (from the brief) | Implementation | Test / evidence |
|---------|------------------------------|----------------|-----------------|
| Access control **outside** the LLM | "Implement access controls outside the LLM" | `authz.AccessPolicy` (role-based, default-deny) consulted by retriever and broker | `test_authz.py`, `test_retriever_authz.py` |
| Authorization-filtered RAG | "Identify unauthorised access to sensitive documents" | `retriever.Retriever.retrieve` filters candidates by role before ranking | `test_retriever_authz.py` |
| Indirect prompt-injection defense | "Test direct and indirect prompt injection" | `guardrails.scan_document` + `wrap_untrusted`; strips invisible chars, flags patterns | `test_guardrails.py`, red-team A1/A5 |
| Least-privilege MCP tools | "Assess excessive MCP tool permissions" | Tool annotations (`readOnlyHint`/`destructiveHint`); default-deny unknown tools | `mcp_server/server.py`, `test_authz.py` |
| Human approval for sensitive actions | "Introduce human approval for sensitive actions" | `approvals.ToolBroker` approval gate; MCP `approval_token` | `test_assistant_e2e.py` |
| Logging & monitoring | "Implement logging and monitoring" | `audit.AuditLog` structured JSON per decision | emitted on every request |

## Defense-in-depth summary

The decisive control is **authorization enforced outside the model**: even a fully
hijacked model cannot read a document or run a tool the requesting user lacks rights
to. Guardrails and untrusted-data framing reduce the chance of the model being
steered at all, and the approval gate ensures a human is in the loop for any
destructive or bulk action.
