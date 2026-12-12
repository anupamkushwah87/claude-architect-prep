"""Preview which .claude/rules/*.md files would load for a given file (lesson 22 helper).

Usage:  python tools/rules_for.py sample_app app/api/orders.py

Reads the `paths:` frontmatter (YAML list or inline ["a", "b"]). Rules without `paths` are global.
Claude Code's own matcher is authoritative; this is a review aid for CI and code review.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path, PurePosixPath


def rule_paths(rule: Path) -> list[str] | None:
    m = re.match(r"^---\n(.*?)\n---\n", rule.read_text(encoding="utf-8"), re.S)
    if not m or "paths:" not in m.group(1):
        return None
    block = m.group(1).split("paths:", 1)[1]
    inline = re.match(r"\s*\[(.*?)\]", block)
    if inline:
        return [g.strip().strip("\"'") for g in inline.group(1).split(",") if g.strip()]
    return re.findall(r"^\s*-\s*[\"']?([^\"'\n]+)[\"']?\s*$", block, re.M)


def matches(file: str, glob: str) -> bool:
    p = PurePosixPath(file)
    if hasattr(p, "full_match"):                         # Python 3.13+
        return p.full_match(glob)
    rx = re.escape(glob).replace(r"\*\*/", "(?:.*/)?").replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
    return re.fullmatch(rx, file) is not None


def rules_for(repo: Path, file: str) -> list[str]:
    loaded = []
    for rule in sorted((repo / ".claude" / "rules").glob("*.md")):
        globs = rule_paths(rule)
        if globs is None or any(matches(file, g) for g in globs):
            loaded.append(rule.name)
    return loaded


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    print(rules_for(Path(sys.argv[1]), sys.argv[2]))
