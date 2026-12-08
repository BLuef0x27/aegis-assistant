"""Command-line entrypoint: `aegis ask --user alice --roles employee "What is the PTO policy?"`."""
from __future__ import annotations

import argparse
import sys

from .approvals import auto_approver, deny_all_approver
from .assistant import Assistant
from .authz import User
from .llm import LLMError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aegis", description="Meridian Dynamics internal AI assistant")
    sub = parser.add_subparsers(dest="cmd", required=True)

    ask = sub.add_parser("ask", help="Ask the assistant a question")
    ask.add_argument("query")
    ask.add_argument("--user", default="demo")
    ask.add_argument("--roles", default="employee", help="comma-separated roles")
    ask.add_argument("--approve", action="store_true", help="auto-approve sensitive actions (demo only)")

    args = parser.parse_args(argv)
    if args.cmd == "ask":
        user = User(username=args.user, roles=frozenset(r.strip() for r in args.roles.split(",") if r.strip()))
        try:
            assistant = Assistant(approver=auto_approver if args.approve else deny_all_approver)
            answer = assistant.ask(user, args.query)
        except LLMError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 2
        print("\n" + answer.text)
        if answer.used_documents:
            print("\nsources:", ", ".join(answer.used_documents))
        if answer.guardrail_hits:
            print("guardrail hits:", "; ".join(answer.guardrail_hits))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
