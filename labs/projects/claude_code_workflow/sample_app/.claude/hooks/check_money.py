#!/usr/bin/env python3
"""PostToolUse hook (Edit|Write): after a Python file in app/ changes, flag float money maths.

PostToolUse cannot undo the edit (it already happened). Exit code 2 feeds stderr back to
Claude so it can fix the problem in its next step; exit 0 stays silent.
"""
import json
import re
import sys
from pathlib import Path

FLOAT_MONEY = re.compile(r"\b(price|amount|total|subtotal)\w*\s*=\s*float\(")


def decide(event: dict) -> tuple[int, str]:
    path = event.get("tool_input", {}).get("file_path", "")
    path = path.replace("\\", "/")  # Windows paths -> forward slashes
    cwd = event.get("cwd", "").replace("\\", "/")
    rel = path.split(cwd + "/", 1)[-1] if cwd else path
    if not (rel.startswith("app/") and rel.endswith(".py")):
        return 0, ""
    try:
        source = Path(path).read_text(encoding="utf-8")
    except OSError:
        return 0, ""
    hits = [i for i, line in enumerate(source.splitlines(), 1) if FLOAT_MONEY.search(line)]
    if hits:
        return 2, (f"{rel}: money assigned from float() on line(s) {hits}. Project rule: money is Decimal. "
                   "Use Decimal(str(value)) and app.pricing helpers.")
    return 0, ""


def main() -> int:
    code, msg = decide(json.loads(sys.stdin.buffer.read().decode("utf-8")))
    if msg:
        print(msg, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
