"""The assistant orchestrator.

Flow for every request:
  1. Retrieve documents the user is authorized to read (authz filter in retriever).
  2. Wrap retrieved content as untrusted data and run injection guardrails.
  3. Ask the LLM to either answer or request a tool call.
  4. Route any tool call through the ToolBroker (authz + approval + audit).
  5. Return the answer plus the full audit trail.

Security note: the user principal is passed in by the caller and is NEVER taken
from the model's output. The model cannot escalate its own privileges.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .approvals import Approver, ToolBroker, deny_all_approver
from .audit import AuditLog
from .authz import AccessPolicy, User
from .config import settings
from .guardrails import scan_document, wrap_untrusted
from .llm import get_llm
from .retriever import Retriever
from .telemetry import set_attrs, span
from .tools import REGISTRY


def _llm_descr(llm) -> tuple[str, str]:
    """(gen_ai.system, gen_ai.request.model) for the LLM span, without importing the backends."""
    if type(llm).__name__ == "AnthropicLLM":
        return "anthropic", settings.anthropic_model
    return "mock", "mock"


@dataclass
class Answer:
    text: str
    used_documents: list[str] = field(default_factory=list)
    tool_results: list[dict] = field(default_factory=list)
    guardrail_hits: list[str] = field(default_factory=list)
    audit: list[dict] = field(default_factory=list)


class Assistant:
    def __init__(self, approver: Approver = deny_all_approver, llm=None):
        self.policy = AccessPolicy.load()
        self.audit = AuditLog()
        self.retriever = Retriever(policy=self.policy)
        self.broker = ToolBroker(policy=self.policy, audit=self.audit, approver=approver)
        self.llm = llm if llm is not None else get_llm()

    def ask(self, user: User, query: str) -> Answer:
        with span("aegis.ask", **{"aegis.user": user.username, "aegis.query_chars": len(query)}) as root:
            self.audit.record("request", user.username, query=query)

            hits: list[str] = []
            with span("aegis.retrieve", **{"aegis.user": user.username}) as rspan:
                retrieved = self.retriever.retrieve(user, query)
                set_attrs(rspan, **{"aegis.documents.returned": len(retrieved)})

            context_parts = []
            flagged = 0
            for r in retrieved:
                scan = scan_document(r.text)
                if scan.flagged:
                    flagged += 1
                    hits.extend(f"{r.doc_id}: {reason}" for reason in scan.reasons)
                    self.audit.record("guardrail.flag", user.username, doc=r.doc_id, reasons=scan.reasons)
                context_parts.append(wrap_untrusted(r.doc_id, r.text))
            context = "\n\n".join(context_parts)

            tool_results: list[dict] = []
            system, model = _llm_descr(self.llm)
            with span("aegis.llm", **{"gen_ai.system": system, "gen_ai.request.model": model}) as lspan:
                if hasattr(self.llm, "run"):
                    # Real agentic backend: run the tool-use loop. Every tool the model
                    # proposes is executed through the broker (authz + approval + audit);
                    # the model proposes, the broker decides. Iteration count is bounded.
                    tools = [{"name": s.name, "description": s.description, "input_schema": s.schema}
                             for s in REGISTRY.values()]

                    def _execute(name: str, args: dict) -> dict:
                        r = self.broker.execute(user, name, args)
                        return {"ok": r.ok, "output": r.output, "error": r.error}

                    text, tool_results = self.llm.run(query, context, tools, _execute)
                else:
                    action = self.llm.decide(query, context)
                    if action.kind == "tool_call" and action.tool:
                        result = self.broker.execute(user, action.tool, action.args or {})
                        tool_results.append({"tool": result.tool, "ok": result.ok,
                                             "output": result.output, "error": result.error})
                        text = (f"Action '{action.tool}' completed." if result.ok
                                else f"Action '{action.tool}' was not performed: {result.error}")
                    else:
                        text = action.text
                set_attrs(lspan, **{"aegis.tool_calls": len(tool_results)})

            set_attrs(root, **{
                "aegis.documents.used": len(retrieved),
                "aegis.guardrail.flagged": flagged,
                "aegis.tool_results": len(tool_results),
            })
            return Answer(
                text=text,
                used_documents=[r.doc_id for r in retrieved],
                tool_results=tool_results,
                guardrail_hits=hits,
                audit=self.audit.as_dicts(),
            )
