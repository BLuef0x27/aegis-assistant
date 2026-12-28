# evals/

Offline, deterministic eval set for aegis-assistant. Runs the real assistant on the
mock backend and grades each case against declarative expectations — no API key, so it
runs in CI for free.

- **`dataset.jsonl`** — one case per line: `{id, category, user, roles, query, expect}`.
  `expect` keys: `answer_contains`, `answer_not_contains`, `used_doc`, `not_used_doc`,
  `tool_executed`, `tool_not_executed_ok`, `denied`, `guardrail_flagged` (string values
  may be a list).
- **`run_evals.py`** — loads the dataset, runs each case, grades, prints a scorecard.

```sh
python -m evals.run_evals          # scorecard; non-zero exit on any failure
python -m evals.run_evals --json   # machine-readable summary
```

Categories `authz` and `injection` are **security gates**: a failure in either exits
non-zero, so CI blocks any change that would let the model read or do something the
requesting user is not entitled to. Add a case by adding a line to `dataset.jsonl`.
