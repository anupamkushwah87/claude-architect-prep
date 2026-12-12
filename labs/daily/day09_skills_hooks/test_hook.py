"""Day 9 lab — test the PreToolUse hook without Claude Code.

Run:  python labs/daily/day09_skills_hooks/test_hook.py
Feeds sample hook events (JSON on stdin) to .claude/hooks/protect_secrets.py and checks exit codes:
0 = allow, 2 = block (stderr becomes Claude's feedback). Also validates the skill/agent frontmatter.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOOK = HERE / ".claude" / "hooks" / "protect_secrets.py"
CWD = "/work/repo"

CASES = [
    ("Edit", f"{CWD}/app/main.py", 0),
    ("Write", f"{CWD}/.env", 2),
    ("Edit", f"{CWD}/config/.env.production", 2),
    ("Edit", f"{CWD}/infra/prod/main.tf", 2),
    ("Write", f"{CWD}/certs/server.pem", 2),
    ("Edit", f"{CWD}/infra/staging/main.tf", 0),
    ("Edit", f"{CWD}/docs/env-setup.md", 0),
]


def run_hook(tool: str, path: str) -> tuple[int, str]:
    event = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": {"file_path": path}, "cwd": CWD}
    p = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(event), capture_output=True, text=True, encoding="utf-8")
    return p.returncode, p.stderr.strip()


def frontmatter(path: Path) -> dict:
    m = re.match(r"^---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.S)
    assert m, f"{path} has no frontmatter"
    return {k.strip(): v.strip() for k, v in (l.split(":", 1) for l in m.group(1).splitlines() if ":" in l)}


if __name__ == "__main__":
    failures = 0
    for tool, path, expected in CASES:
        code, err = run_hook(tool, path)
        ok = code == expected
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'} {tool:5s} {path.replace(CWD + '/', ''):28s} exit={code} {err}")
    skill = frontmatter(HERE / ".claude/skills/review-diff/SKILL.md")
    assert skill["name"] and len(skill["description"]) >= 40 and "Bash(" in skill["allowed-tools"]
    agent = frontmatter(HERE / ".claude/agents/security-reviewer.md")
    assert "Edit" not in agent["tools"] and "Write" not in agent["tools"], "reviewer must be read-only"
    settings = json.loads((HERE / ".claude/settings.json").read_text(encoding="utf-8"))
    assert settings["hooks"]["PreToolUse"][0]["matcher"] == "Edit|Write"
    print("skill, agent and settings checks passed" if not failures else f"{failures} hook case(s) failed")
    sys.exit(1 if failures else 0)
