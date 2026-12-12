# Frequently confused concepts

*Last reviewed 2026-12-12.*

| Pair | Difference |
|---|---|
| Workflow vs agent | Code decides steps vs model decides steps |
| `end_turn` vs `max_tokens` | Finished vs truncated |
| Subagent context vs parent context | Isolated; nothing inherited unless passed |
| Resume vs fork | Continue same session vs branch a new one (files shared!) |
| PreToolUse vs PostToolUse | Prevent/modify before vs react/normalise after |
| Hook vs CLAUDE.md rule | Deterministic enforcement vs guidance |
| CLAUDE.md vs skill | Always-loaded facts vs on-demand procedure |
| Subdirectory CLAUDE.md vs path rule | Directory scope vs glob scope |
| User vs project scope | Personal (`~/.claude`) vs shared (repo) |
| `.mcp.json` vs `settings.json` | MCP servers vs permissions/hooks/settings |
| MCP tool vs resource | Action vs readable context |
| MCP protocol error vs `isError` result | Transport/protocol problem vs tool failure the model should see |
| Glob vs Grep | Paths vs contents |
| Edit vs Write | Targeted change vs new file/full rewrite |
| Strict tools vs structured outputs | Tool inputs vs final response |
| Schema-valid vs correct | Shape guaranteed vs values must be validated |
| `tool_choice: none` vs removing tools | Tools stay defined (cache-stable) vs prefix changes |
| Batch vs synchronous | Cheap/async (≤24h) vs immediate |
| `/compact` vs `/clear` | Summarise and continue vs start fresh |
| Empty result vs error | Succeeded with nothing vs did not complete |
| Escalate vs clarify | Human needed vs one question resolves it |
| Aggregate vs segmented accuracy | Average vs per type/field |
| Confidence vs calibrated confidence | Self-report vs measured against labels |
| Conflict vs temporal difference | Disagreement vs different periods |
