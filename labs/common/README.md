# labs/common

`lab.py` gives every lab the same two modes:

| Mode | How | What it tests |
|---|---|---|
| Online | default; needs `ant auth login` (or `ANTHROPIC_API_KEY`) | real model behaviour |
| Offline | `--offline` or `LAB_OFFLINE=1` | your control flow (loops, gates, retries, validation) with scripted replies |

The fake client returns genuine `anthropic.types.Message` / `ParsedMessage` objects, so the code you write is identical in both modes.
