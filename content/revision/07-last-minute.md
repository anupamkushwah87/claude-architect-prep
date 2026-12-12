# Last-minute review sheet

*Read on exam day. Completing this course does not guarantee a pass.*

1. **Deterministic requirement → code** (gate, hook, permission, pipeline step). Prompts are probabilistic.
2. **Format requirement → schema** (structured outputs / strict tools) + business validation.
3. **Context problem → isolation, explicit passing, case facts, summaries, scratchpads.**
4. **Tool problem → description, scope, structured errors, concise outputs.**
5. **Config problem → right file, right scope** (project vs user, rules `paths`, `.mcp.json` env vars).
6. Subagents inherit nothing; only their final message returns.
7. Forced tool choice is rejected on some current models; use structured outputs.
8. Batches: 50%, ≤24h, `custom_id`, no tool loops — never for blocking checks.
9. Independent review beats self-review; per-file + integration passes.
10. Escalate on explicit request, policy gap, authority limit, no progress — not on sentiment alone.
11. Never mask failures as empty results; propagate structured errors with partial results.
12. Aggregate accuracy hides segments; calibrate confidence on labelled data.
13. Keep claim → source → date through synthesis; show conflicts.
14. Time: ~2 min/question, flag and return, never leave blanks. Multi-response: choose exactly the requested number.
15. Practice percentages do **not** convert to the 720/1000 scaled score.
