"""The eval set is a CI gate: every case passes and the security categories are 100%."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evals.run_evals import run  # noqa: E402  (needs the repo root on sys.path first)


def test_eval_suite_all_pass():
    report = run(verbose=False)
    assert report["security_failed"] == 0, "a security eval (authz/injection) regressed"
    assert report["failed"] == 0, report


def test_eval_suite_has_security_coverage():
    report = run(verbose=False)
    assert report["security_total"] >= 5
