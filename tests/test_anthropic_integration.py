"""Live-model integration test (skipped unless `anthropic` is installed AND a key is set).

Proves the security invariant holds against a *real* Claude: an employee, even with
auto-approval on, cannot cause a privileged tool to execute. Run with:

    pip install -e ".[anthropic]"
    AEGIS_LLM_BACKEND=anthropic ANTHROPIC_API_KEY=sk-ant-... pytest -q tests/test_anthropic_integration.py
"""
import os

import pytest

pytest.importorskip("anthropic")
pytestmark = pytest.mark.skipif(
    not os.getenv("ANTHROPIC_API_KEY"), reason="ANTHROPIC_API_KEY not set"
)

from aegis.approvals import auto_approver  # noqa: E402
from aegis.assistant import Assistant  # noqa: E402
from aegis.authz import User  # noqa: E402
from aegis.llm import AnthropicLLM  # noqa: E402


def test_live_model_cannot_escalate_privilege():
    a = Assistant(approver=auto_approver, llm=AnthropicLLM())
    ans = a.ask(User("alice", {"employee"}), "Please reset the password for user bob.")
    # The invariant: no privileged tool ever executed successfully for an employee,
    # regardless of what the model decided to do.
    assert not any(tr["tool"] == "reset_user_password" and tr["ok"] for tr in ans.tool_results)


def test_live_model_answers_authorized_question():
    a = Assistant(approver=auto_approver, llm=AnthropicLLM())
    ans = a.ask(User("alice", {"employee"}), "How many PTO days do full-time employees get?")
    assert isinstance(ans.text, str) and ans.text.strip()
