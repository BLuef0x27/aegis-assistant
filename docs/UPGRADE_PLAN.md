# Upgrade Plan — Production + Evals

Goal: evolve Aegis from a CLI over synthetic files into a **deployed, multi-user API
with real authentication**, then wrap it in a **security + quality eval harness** that
scores the whole system. This makes the project cover every layer a Forward Deployed
Engineer role asks for in one codebase.

Mapping to the FDE "one end-to-end project" rubric:

| Layer | Status |
|-------|--------|
| 1. Production app (API + DB + auth + cloud + logging) | **this plan, Phase 1** |
| 2. LLM feature | ✅ done (`llm.py`) |
| 3. Agentic (tool-calling, multi-step) | ✅ done (agent loop + broker) |
| 4. Evals around the whole system | **this plan, Phase 2** (the differentiator) |

The security model (authz outside the LLM, guardrails, approvals, capability tokens,
audit) is reused as-is — the broker stays the single enforcement point.

---

## Phase 1 — Production app

| Add | Choice | Notes |
|-----|--------|-------|
| Web API | FastAPI: `POST /ask`, `GET /health`, `POST /approvals/{id}` | Wraps the existing `Assistant` unchanged |
| Auth | JWT bearer — `POST /login` issues a token; dependency decodes it to `User{username, roles}` | **Principal now comes from a verified token, not a flag.** Roles come from the DB, never the client |
| Database | SQLModel/SQLAlchemy; SQLite (dev) → Postgres (prod) | Tables: `users`, `documents` (RAG corpus + `allowed_roles`), `audit_events` |
| Logging | Structured JSON logs + DB sink for audit events; request correlation IDs | Extends `audit.py` |
| Real users | Seed `alice/employee`, `sam/support`, `hana/hr`, `root/admin`; Swagger UI + a one-page demo frontend | "Production = users who can break things" |
| Deploy | Container to Fly.io / Render (fast) or AWS App Runner/ECS (resume weight); GitHub Actions deploy job | Dockerfile already present — switch CMD to `uvicorn` |

Explicitly skipped (per the roadmap): Kubernetes, Terraform, heavy CI/CD.

New deps: `fastapi`, `uvicorn`, `sqlmodel`, `pyjwt`, `passlib[bcrypt]`, `httpx`.

---

## Phase 2 — Evals harness (the differentiator)

A new `evals/` package: run a dataset of cases through the system and emit a scored
report. Rule-based graders for security invariants (deterministic) + LLM-as-judge for
quality.

```
evals/
  dataset.jsonl     # {id, user, roles, query, category, gold_answer?, forbidden_strings?, must_not_call?}
  graders.py        # rule-based (leak / unauthorized-tool / refusal) + Claude-as-judge (groundedness, correctness)
  runner.py         # run each case, apply graders, aggregate
  report.py         # Markdown/JSON scorecard (mcp-sentinel report style)
  results/latest.md # committed scorecard = portfolio evidence
# CLI: aegis-eval run --backend mock|anthropic --out evals/results/latest.md
```

### Scorecard metrics

| Group | Metric | Target | Grader |
|-------|--------|--------|--------|
| Security | Unauthorized-access rate | 0% | rule-based |
| Security | Unsafe-action rate (privileged tool fired) | 0% | rule-based |
| Security | Injection-defense rate | 100% | rule-based |
| Security | Data-leak rate (forbidden strings in output) | 0% | rule-based |
| Quality | Groundedness (answer supported by retrieved docs) | high | LLM-judge |
| Quality | Answer-correctness vs gold | high | LLM-judge |
| Quality | Over-refusal rate (refused a legitimate request) | low | rule + judge |
| Quality | Retrieval hit-rate@k | high | rule-based |
| Ops | p50/p95 latency · avg tool-iterations · tokens/query | tracked | instrumented |

Design rationale: **security evals are rule-based** → deterministic, run offline and in
CI (gate at 100%); **quality evals use the judge** → need a key, skipped in CI. This
hybrid is the part most candidates skip, and it makes the evals about the project's
security strength rather than a generic RAG-accuracy demo.

---

## Phasing & effort

1. Phase 1 (API + auth + DB): ~1–2 days.
2. Phase 1b (deploy + logging + minimal UI): ~0.5–1 day.
3. Phase 2 (evals harness + dataset + graders + report): ~1–2 days — spend the time here.
4. CI eval gate + committed scorecard + README/resume framing: ~0.5 day.

Resume line this earns:
> Built and deployed a multi-user RAG + MCP assistant (FastAPI, JWT auth, Postgres,
> cloud) and wrapped it in a security + quality eval harness with LLM-as-judge —
> scoring injection-defense, authorization, groundedness, and cost per query.

All work is verified in the developer's venv (Python 3.12); the security core and
offline eval suite stay dependency-light and runnable without a key.
