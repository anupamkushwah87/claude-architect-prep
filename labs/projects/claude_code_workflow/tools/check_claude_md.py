"""Memory-file health check (lesson 21). Exit 1 on problems.

Usage:  python tools/check_claude_md.py sample_app
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

MAX_LINES = 200


def check_repo(root: Path) -> list[str]:
    problems = []
    main = next((p for p in (root / "CLAUDE.md", root / ".claude" / "CLAUDE.md") if p.exists()), None)
    if main is None:
        return ["No project CLAUDE.md (./CLAUDE.md or ./.claude/CLAUDE.md)"]
    for md in [main, *sorted(p for p in root.rglob("CLAUDE.md") if p != main)]:
        text = md.read_text(encoding="utf-8")
        if len(text.splitlines()) > MAX_LINES:
            problems.append(f"{md}: {len(text.splitlines())} lines; move topics into .claude/rules/ or skills")
        for ref in re.findall(r"(?m)(?:^|\s)@([\w./-]+\.md)", text):          # @imports must resolve
            if not (md.parent / ref).exists() and not (root / ref).exists():
                problems.append(f"{md}: broken import @{ref}")
    if not re.search(r"(?i)\btest", main.read_text(encoding="utf-8")):
        problems.append("CLAUDE.md does not say how to run tests")
    gi = root / ".gitignore"
    if not gi.exists() or "settings.local.json" not in gi.read_text(encoding="utf-8"):
        problems.append(".claude/settings.local.json should be git-ignored")
    return problems


if __name__ == "__main__":
    issues = check_repo(Path(sys.argv[1] if len(sys.argv) > 1 else "."))
    print("\n".join(issues) or "CLAUDE.md layout OK")
    sys.exit(1 if issues else 0)
