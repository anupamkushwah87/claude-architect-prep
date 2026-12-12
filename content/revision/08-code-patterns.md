# Code patterns cheat sheet

*Verified against anthropic 2.20, claude-agent-sdk 0.2.172 and mcp 2.3 on 2026-12-12.*

## Manual agent loop (Messages API)
```python
while True:
    resp = client.messages.create(model="claude-opus-5-5", max_tokens=4000, tools=TOOLS, messages=messages)
    if resp.stop_reason != "tool_use":
        break
    messages.append({"role": "assistant", "content": resp.content})
    results = []
    for b in resp.content:
        if b.type == "tool_use":
            try:
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": run(b.name, b.input)})
            except ToolFailure as e:
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": str(e), "is_error": True})
    messages.append({"role": "user", "content": results})
```

## Structured output
```python
from pydantic import BaseModel
class Invoice(BaseModel):
    invoice_number: str
    total: float
    po_number: str | None
resp = client.messages.parse(model="claude-opus-5-5", max_tokens=2000, output_format=Invoice,
                             messages=[{"role": "user", "content": doc}])
invoice = resp.parsed_output
```

## Agent SDK with a subagent and a hook
```python
from claude_agent_sdk import query, ClaudeAgentOptions, AgentDefinition, HookMatcher

async def block_env(input_data, tool_use_id, context):
    if ".env" in str(input_data.get("tool_input", {})):
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                "permissionDecision": "deny", "permissionDecisionReason": "Secrets files are off limits"}}
    return {}

options = ClaudeAgentOptions(
    allowed_tools=["Read", "Grep", "Glob", "Agent"],
    agents={"reviewer": AgentDefinition(description="Reviews diffs for bugs. Use after code changes.",
                                        prompt="You are a strict reviewer...", tools=["Read", "Grep", "Glob"])},
    hooks={"PreToolUse": [HookMatcher(matcher="Read|Edit|Write", hooks=[block_env])]},
    max_turns=20,
)
async for msg in query(prompt="Review the last commit", options=options):
    ...
```

## MCP server (Python, mcp 2.x)
```python
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
server = MCPServer("orders")
@server.tool()
def lookup_order(order_id: str) -> dict:
    """Get ONE order's status by number (digits only)."""
    if not order_id.isdigit():
        raise ToolError("validation: order_id must be digits, e.g. '5521'")
    ...
```

## Batch
```python
batch = client.messages.batches.create(requests=[
    {"custom_id": doc_id, "params": {"model": "claude-opus-5-5", "max_tokens": 1500, "messages": [...]}}
    for doc_id in ids])
for r in client.messages.batches.results(batch.id):
    if r.result.type == "succeeded": ...
```
