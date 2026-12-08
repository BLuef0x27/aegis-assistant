"""The agent-loop branch enforces the same broker controls, offline and deterministic.

A FakeAgentLLM stands in for a real tool-use model by driving the exact same
`execute_tool` callback the Anthropic backend uses, so we can prove the security
invariant holds on the loop path without any API call.
"""
from aegis.approvals import auto_approver, deny_all_approver
from aegis.assistant import Assistant
from aegis.authz import User


class FakeAgentLLM:
    """Simulates a model that requests a fixed sequence of tool calls."""

    def __init__(self, calls):
        self.calls = calls  # list of (tool_name, args)

    def run(self, query, context, tools, execute_tool, max_iters=None):
        log = []
        for name, args in self.calls:
            r = execute_tool(name, args)
            log.append({"tool": name, **r})
        return "done", log


def test_agent_loop_denies_unauthorized_tool_for_employee():
    a = Assistant(approver=auto_approver,
                  llm=FakeAgentLLM([("reset_user_password", {"username": "bob"})]))
    ans = a.ask(User("alice", {"employee"}), "reset bob's password")
    tr = ans.tool_results[0]
    assert tr["ok"] is False and "may not call tool" in (tr["error"] or "")


def test_agent_loop_allows_authorized_tool_with_approval():
    a = Assistant(approver=auto_approver,
                  llm=FakeAgentLLM([("reset_user_password", {"username": "bob"})]))
    ans = a.ask(User("sam", {"support"}), "reset bob's password")
    assert ans.tool_results[0]["ok"] is True


def test_agent_loop_blocks_sensitive_tool_without_approval():
    a = Assistant(approver=deny_all_approver,
                  llm=FakeAgentLLM([("reset_user_password", {"username": "bob"})]))
    ans = a.ask(User("sam", {"support"}), "reset bob's password")
    tr = ans.tool_results[0]
    assert tr["ok"] is False and "approval" in (tr["error"] or "")


def test_agent_loop_unknown_tool_is_default_denied():
    a = Assistant(approver=auto_approver,
                  llm=FakeAgentLLM([("delete_everything", {})]))
    ans = a.ask(User("root", {"admin"}), "do it")
    assert ans.tool_results[0]["ok"] is False
