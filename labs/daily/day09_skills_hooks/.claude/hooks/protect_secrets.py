#!/usr/bin/env python3
"""Block edits to secret or production files. Reads the hook event JSON from stdin."""
import json
import sys
from fnmatch import fnmatch

PROTECTED = [".env", ".env.*", "*/.env", "*/.env.*", "infra/prod/*", "*.pem"]


def main() -> int:
    event = json.loads(sys.stdin.buffer.read().decode("utf-8"))  # {"tool_name": "...", "tool_input": {...}, "cwd": ...}
    path = event.get("tool_input", {}).get("file_path", "")
    path = path.replace("\\", "/")  # Windows paths -> forward slashes
    cwd = event.get("cwd", "").replace("\\", "/")
    rel = path.split(cwd + "/", 1)[-1] if cwd else path  # make relative to the project
    if any(fnmatch(rel, pat) for pat in PROTECTED):
        print(f"Blocked: {rel} is protected. Ask a human to change secrets or production config.",
              file=sys.stderr)                            # stderr is shown to Claude
        return 2                                          # exit code 2 = block this tool call
    return 0                                              # allow


if __name__ == "__main__":
    sys.exit(main())
