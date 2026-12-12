# Day 10 — CI review lab

- `review.py` — the reviewer (online uses `claude -p`; `--offline` uses `sample_output.json`).
- `prior_findings.json` — findings already posted on the PR (used for dedupe and as context).
- `sample.diff` — the diff the recorded review was produced from. Use it for the lesson 34 exercise:
  drop findings whose `evidence` quote does not occur in the diff (the "Unused import" finding quotes a line that isn't in this diff).

The recorded envelope mirrors the JSON shape of `claude -p --output-format json`; field names other than `result`, `is_error` and `structured_output` are not relied on.
