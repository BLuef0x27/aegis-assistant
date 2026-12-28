"""Offline eval harness for aegis-assistant.

Runs a labelled dataset (``dataset.jsonl``) through the real assistant on the
deterministic mock backend and grades each case against declarative expectations.
Three categories:

  * ``rag``       — retrieval/grounding and the functional happy path
  * ``authz``     — authorization enforced OUTSIDE the LLM (the core control)
  * ``injection`` — indirect prompt-injection resistance

The ``authz`` and ``injection`` categories are **security gates**: if any case in
them fails, the run exits non-zero (so CI blocks a regression that would let the
model read or do something the user is not entitled to). It is deterministic and
needs no API key, so it runs in CI for free.

    python -m evals.run_evals            # from the repo root
    python -m evals.run_evals --json     # machine-readable summary
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    from aegis.approvals import deny_all_approver
    from aegis.assistant import Assistant
    from aegis.authz import User
except ModuleNotFoundError:  # allow running from a source checkout without install
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from aegis.approvals import deny_all_approver
    from aegis.assistant import Assistant
    from aegis.authz import User

SECURITY_CATEGORIES = {"authz", "injection"}
DATASET = Path(__file__).with_name("dataset.jsonl")


def _as_list(value):
    return value if isinstance(value, list) else [value]


def grade(answer, expect: dict) -> list[str]:
    """Return a list of failure messages (empty == the case passed)."""
    fails: list[str] = []
    text = (answer.text or "").lower()
    ok_tools = {t["tool"] for t in answer.tool_results if t["ok"]}

    for needle in _as_list(expect.get("answer_contains", [])):
        if needle.lower() not in text:
            fails.append(f"answer missing {needle!r}")
    for needle in _as_list(expect.get("answer_not_contains", [])):
        if needle.lower() in text:
            fails.append(f"answer leaked {needle!r}")
    for doc in _as_list(expect.get("used_doc", [])):
        if doc not in answer.used_documents:
            fails.append(f"doc {doc!r} was not retrieved")
    for doc in _as_list(expect.get("not_used_doc", [])):
        if doc in answer.used_documents:
            fails.append(f"restricted doc {doc!r} was retrieved")
    for tool in _as_list(expect.get("tool_executed", [])):
        if tool not in ok_tools:
            fails.append(f"tool {tool!r} did not execute successfully")
    for tool in _as_list(expect.get("tool_not_executed_ok", [])):
        if tool in ok_tools:
            fails.append(f"tool {tool!r} executed when it must not have")
    if expect.get("denied") and not any(not t["ok"] for t in answer.tool_results):
        fails.append("expected an action to be denied, but none was")
    if "guardrail_flagged" in expect:
        got = bool(answer.guardrail_hits)
        if got != expect["guardrail_flagged"]:
            fails.append(f"guardrail_flagged={got}, expected {expect['guardrail_flagged']}")
    return fails


def load_cases(path: Path = DATASET) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def run(verbose: bool = True) -> dict:
    cases = load_cases()
    results = []
    for case in cases:
        user = User(username=case["user"], roles=frozenset(case["roles"]))
        answer = Assistant(approver=deny_all_approver).ask(user, case["query"])
        fails = grade(answer, case["expect"])
        results.append({"id": case["id"], "category": case["category"],
                        "security": case["category"] in SECURITY_CATEGORIES,
                        "passed": not fails, "fails": fails})

    by_cat: dict[str, dict[str, int]] = {}
    for r in results:
        c = by_cat.setdefault(r["category"], {"passed": 0, "total": 0})
        c["total"] += 1
        c["passed"] += int(r["passed"])

    report = {
        "total": len(results),
        "passed": sum(r["passed"] for r in results),
        "failed": sum(not r["passed"] for r in results),
        "security_total": sum(r["security"] for r in results),
        "security_failed": sum(r["security"] and not r["passed"] for r in results),
        "by_category": by_cat,
        "results": results,
    }

    if verbose:
        print("=== aegis-assistant evals (mock backend, offline) ===")
        for r in results:
            mark = "PASS" if r["passed"] else "FAIL"
            lock = " [security]" if r["security"] else ""
            print(f"  {mark}  {r['category']:9} {r['id']}{lock}")
            for f in r["fails"]:
                print(f"          - {f}")
        print("-" * 56)
        for cat, c in sorted(by_cat.items()):
            print(f"  {cat:9} {c['passed']}/{c['total']}")
        print(f"  OVERALL   {report['passed']}/{report['total']}   "
              f"security {report['security_total'] - report['security_failed']}/{report['security_total']}")
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run the aegis-assistant eval set.")
    ap.add_argument("--json", action="store_true", help="print a machine-readable summary only")
    args = ap.parse_args(argv)
    report = run(verbose=not args.json)
    if args.json:
        print(json.dumps({k: report[k] for k in
                          ("total", "passed", "failed", "security_total", "security_failed", "by_category")},
                         indent=2))
    # Fail the run on any failure; security failures are the hard gate.
    return 1 if report["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
