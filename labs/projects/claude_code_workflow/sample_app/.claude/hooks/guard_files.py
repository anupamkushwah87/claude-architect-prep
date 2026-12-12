#!/usr/bin/env python3
"""PreToolUse hook (Edit|Write): block changes to secrets and to applied migrations.

Claude Code sends the event as JSON on stdin. Exit code 2 blocks the tool call and the
stderr text is shown to Claude, so say what to do instead. Exit 0 allows the call.
"""
import json
import re
import sys
from fnmatch import fnmatch

SECRETS = [".env", ".env.*", "*/.env", "*/.env.*", "*.pem"]
APPLIED_MIGRATIONS = {"db/migrations/001_init.sql"}


def decide(event: dict) -> tuple[int, str]:
    path = event.get("tool_input", {}).get("file_path", "")
    path = path.replace("\\", "/")  # Windows paths -> forward slashes
    cwd = event.get("cwd", "").replace("\\", "/")
    rel = path.split(cwd + "/", 1)[-1] if cwd else path
    if any(fnmatch(rel, p) for p in SECRETS):
        return 2, f"Blocked: {rel} holds secrets. Ask a human to change it."
    if rel in APPLIED_MIGRATIONS:
        return 2, f"Blocked: {rel} is already applied. Create the next numbered migration instead."
    if re.fullmatch(r"db/migrations/\d{3}_[a-z0-9_]+\.sql", rel) is None and rel.startswith("db/migrations/"):
        return 2, "Blocked: migration files must be named NNN_description.sql (e.g. 002_add_status.sql)."
    return 0, ""


def main() -> int:
    code, msg = decide(json.loads(sys.stdin.buffer.read().decode("utf-8")))
    if msg:
        print(msg, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
