"""Day 8 lab — check a repository's Claude Code memory layout.

Run:  python labs/daily/day08_claude_code_setup/check_config.py labs/daily/day08_claude_code_setup/example
Exit code 0 = OK, 1 = problems found (usable as a CI step).
"""
import json
import re
import sys
from pathlib import Path

MAX_LINES = 200
SECRET = re.compile(r"(?i)(api[_-]?key|secret|password|token)\s*[:=]\s*\S{8,}")


def check_repo(root: Path) -> list[str]:
    problems = []
    main = next((p for p in (root / "CLAUDE.md", root / ".claude" / "CLAUDE.md") if p.exists()), None)
    if main is None:
        return ["No project CLAUDE.md (./CLAUDE.md or ./.claude/CLAUDE.md)"]
    text = main.read_text(encoding="utf-8")
    if len(text.splitlines()) > MAX_LINES:
        problems.append(f"{main} has {len(text.splitlines())} lines; move topics into .claude/rules/")
    for ref in re.findall(r"(?m)(?:^|\s)@([\w./-]+\.md)", text):            # @imports must resolve
        if not (main.parent / ref).exists() and not (root / ref).exists():
            problems.append(f"Broken import @{ref}")
    if not re.search(r"(?i)\btest", text):
        problems.append("CLAUDE.md does not say how to run tests")
    for f in [main, *(root / ".claude" / "rules").glob("*.md")]:
        if SECRET.search(f.read_text(encoding="utf-8")):
            problems.append(f"{f} appears to contain a secret — memory files are committed")
    settings = root / ".claude" / "settings.json"
    if settings.exists():
        try:
            perms = json.loads(settings.read_text(encoding="utf-8")).get("permissions", {})
            if not any(".env" in r for r in perms.get("deny", [])):
                problems.append("settings.json: consider denying Read/Edit of .env files")
        except json.JSONDecodeError as e:
            problems.append(f"settings.json is not valid JSON: {e}")
    else:
        problems.append("No .claude/settings.json with permission rules")
    gi = root / ".gitignore"
    if not gi.exists() or "settings.local.json" not in gi.read_text(encoding="utf-8"):
        problems.append(".claude/settings.local.json should be git-ignored")
    return problems


if __name__ == "__main__":
    issues = check_repo(Path(sys.argv[1] if len(sys.argv) > 1 else "."))
    print("\n".join(issues) or "CLAUDE.md layout OK")
    sys.exit(1 if issues else 0)
