# Domain 2 summary — Tool design & MCP integration (18%)

*Last reviewed 2026-12-12. Instructor summary, not official text.*

## 2.1 Tool interfaces
- Descriptions drive selection: purpose, when/when not, parameters (formats, examples, enums), outputs, limits.
- Split overloaded tools or use described enums; consolidate always-together calls into task-level tools.
- Concise, meaningful outputs; surface ambiguity (return all candidates) instead of first-match.
- Make unsafe actions impossible (read-only roles), not just discouraged.

## 2.2 Structured errors
- Client tools: `is_error: true` + actionable message. MCP: result with `isError: true` (raise `ToolError` in the Python SDK).
- Categories: validation / not_found / permission / transient / business. Include retryability and what was already tried.
- Never collapse "no results" and "failure". Report partial successes precisely.

## 2.3 Tool distribution & tool choice
- Least privilege per role (reviewer = read-only, synthesiser without search).
- `auto`, `none`, `any`, `tool`; forced choice returns 400 on some current models → structured outputs or auto + strict.
- Agent SDK: `allowed_tools`, `disallowed_tools`, subagent `tools`.

## 2.4 MCP
- Host → clients → servers. Primitives: tools, resources, prompts. Transports: stdio, Streamable HTTP.
- Scopes: project `.mcp.json` (committed, approval prompt), user, local. Secrets via `${ENV_VAR}`.
- `claude mcp add|list`, `/mcp` for status/OAuth. Tool names: `mcp__server__tool`.

## 2.5 Built-in tools
- Glob = paths; Grep = contents; Read (ranges, images/PDF); Edit = unique targeted replace; Write = new/full rewrite; Bash = run programs.
- Search first, read selectively, verify by running tests.
