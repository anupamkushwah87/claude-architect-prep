# app/api — subtree memory (loaded when Claude works in this folder)

- Handlers take a plain `dict` payload and return a `(status_code, body_dict)` tuple.
- Validate every field before use; return `(400, {"error": "...", "field": "..."})` on bad input.
- Never let an exception escape a handler; map it to a 4xx/5xx body.
