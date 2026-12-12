# Domain 1 summary — Agentic architecture & orchestration (27%)

*Last reviewed 2026-12-12. Instructor summary, not official text.*

## 1.1 Agentic loops
- Loop on `stop_reason == "tool_use"`; stop on `end_turn`; treat `max_tokens` as incomplete; resend on `pause_turn`.
- Append the **full** assistant `content`, then one user message with every `tool_result` (matching `tool_use_id`, `is_error` on failures).
- Safety caps (iterations/budget) are guardrails, not completion logic. Give the agent explicit completion criteria.
- Prefer workflows (code-defined steps) for predictable processes; agents for open-ended tasks.

## 1.2 Coordinator–subagent
- Coordinator: decompose, delegate, evaluate, integrate. Subagents: focused work in isolated contexts.
- Coverage gaps with healthy subagents → look at the coordinator's decomposition.
- Route communication through the hub for observability; select subagents dynamically.

## 1.3 Subagent invocation & context passing
- Subagents don't inherit parent history — pass goal, constraints, relevant facts and output format explicitly.
- Only the final message returns: require complete, structured results (claims + sources).
- Agent SDK: `AgentDefinition(description, prompt, tools, model)`; parent needs the `Agent` (formerly `Task`) tool; parallel = multiple Agent calls in one turn.

## 1.4 Enforcement & handoffs
- "Must always" → code gates / hooks with actionable errors. Gate state comes from your system, not the model's claims.
- Irreversible actions → enforced human confirmation.
- Handoff package: reason, verified facts, actions taken, open items, recommendation.

## 1.5 Hooks
- PreToolUse: allow/deny/ask, `updatedInput`, reasons. PostToolUse: `additionalContext`, MCP output replacement, normalisation, audit logs.
- Claude Code command hooks block with exit code 2 (stderr → Claude).
- Normalise data (dates, units) in code, not by asking the model to be careful.

## 1.6 Decomposition
- Fixed chains for known steps; dynamic plans for discovery-driven tasks.
- Per-file + cross-file passes for large reviews; shared criteria for parallel subtasks; gates between steps.

## 1.7 Sessions
- `resume` (specific), `continue_conversation`/`-c` (latest), `fork_session` (branch; files not isolated).
- Resumed tool results may be stale — re-fetch volatile facts or start fresh with a structured summary.
- Long jobs: state manifests + idempotent steps.
