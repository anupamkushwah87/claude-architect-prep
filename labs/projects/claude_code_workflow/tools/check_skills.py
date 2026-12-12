"""House rules for skills and subagents (lesson 23/24). Exit 1 on problems, so CI can run it.

Usage:  python tools/check_skills.py sample_app
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

REQUIRED = ("name", "description")
READ_ONLY_HINTS = ("read-only", "review", "cannot edit")


def frontmatter(path: Path) -> dict:
    m = re.match(r"^---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S)
    if not m:
        return {}
    return {k.strip(): v.strip() for k, v in (line.split(":", 1) for line in m.group(1).splitlines() if ":" in line)}


def check_skills(root: Path) -> list[str]:
    problems = []
    for skill in sorted((root / ".claude" / "skills").glob("*/SKILL.md")):
        fm = frontmatter(skill)
        for key in REQUIRED:
            if not fm.get(key):
                problems.append(f"{skill}: missing '{key}'")
        if fm.get("name") and fm["name"] != skill.parent.name:
            problems.append(f"{skill}: name '{fm['name']}' differs from folder '{skill.parent.name}'")
        if len(fm.get("description", "")) < 40:
            problems.append(f"{skill}: description too short for reliable auto-invocation")
        tools = fm.get("allowed-tools", "")
        if re.search(r"\bBash\b(?!\()", tools):
            problems.append(f"{skill}: unrestricted Bash in allowed-tools; scope it, e.g. Bash(git diff:*)")
    for agent in sorted((root / ".claude" / "agents").glob("*.md")):
        fm = frontmatter(agent)
        for key in REQUIRED:
            if not fm.get(key):
                problems.append(f"{agent}: missing '{key}'")
        if not fm.get("tools"):
            problems.append(f"{agent}: no 'tools' list, so it inherits every tool; restrict it")
        body = agent.read_text(encoding="utf-8").lower()
        if any(h in body for h in READ_ONLY_HINTS) and re.search(r"\b(Edit|Write|Bash)\b", fm.get("tools", "")):
            problems.append(f"{agent}: describes itself as read-only but has write/exec tools")
    return problems


if __name__ == "__main__":
    out = check_skills(Path(sys.argv[1] if len(sys.argv) > 1 else "."))
    print("\n".join(out) or "skills and agents OK")
    sys.exit(1 if out else 0)
