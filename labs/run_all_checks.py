"""Run every offline lab and every project test suite, then print a pass/fail table.

    python labs/run_all_checks.py            # from the repository root (or from labs/)

Offline means: no network and no API key needed. Passing proves your environment works and the control
flow of each lab behaves as described; it does not measure model quality (run the labs online for that).
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

LABS = Path(__file__).resolve().parent
PY = sys.executable

# (name, command relative to cwd, cwd, setup command or None)
CHECKS = [
    ("day01 first call", ["day01_first_call.py", "--offline"], "daily", None),
    ("day02 agent loop", ["day02_agent_loop.py", "--offline"], "daily", None),
    ("day03 coordinator", ["day03_coordinator.py", "--offline"], "daily", None),
    ("day04 hooks & gates", ["day04_hooks_and_gates.py", "--offline"], "daily", None),
    ("day05 tool design", ["day05_tool_design.py"], "daily", None),
    ("day06 MCP client", ["day06_mcp_client.py"], "daily", None),
    ("day08 CLAUDE.md layout", ["check_config.py", "example"], "daily/day08_claude_code_setup", None),
    ("day09 skills & hooks", ["test_hook.py"], "daily/day09_skills_hooks", None),
    ("day10 CI review", ["review.py", "--offline"], "daily/day10_ci_review", None),
    ("day11 prompt lab", ["day11_prompt_lab.py", "--offline"], "daily", None),
    ("day13 context", ["day13_context.py", "--offline"], "daily", None),
]
PROJECTS = ["support_agent", "research_assistant", "mcp_db_assistant", "claude_code_workflow",
            "invoice_extraction", "knowledge_assistant"]


def run(cmd: list[str], cwd: Path, env: dict) -> tuple[bool, str, float]:
    t = time.time()
    try:
        p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", timeout=300)
        ok, out = p.returncode == 0, (p.stdout + p.stderr)
    except subprocess.TimeoutExpired:
        ok, out = False, "timed out after 300 s"
    return ok, out, time.time() - t


def main() -> int:
    env = {**os.environ, "LAB_OFFLINE": "1", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    rows = []
    for name, args, sub, _ in CHECKS:
        ok, out, secs = run([PY, *args], LABS / sub, env)
        rows.append((name, ok, secs, out))
    with tempfile.TemporaryDirectory() as tmp:          # MCP project needs its demo database
        env_db = {**env, "SUPPORT_DB": str(Path(tmp) / "support.db")}
        for proj in PROJECTS:
            ok, out, secs = run([PY, "-m", "pytest", "-q", "-p", "no:cacheprovider"], LABS / "projects" / proj, env_db)
            summary = next((l for l in reversed(out.splitlines()) if "passed" in l or "failed" in l or "error" in l), "")
            rows.append((f"project {proj}  ({summary.strip('= ')})", ok, secs, out))
    width = max(len(r[0]) for r in rows)
    print(f"{'check':<{width}}  result  seconds")
    for name, ok, secs, _ in rows:
        print(f"{name:<{width}}  {'PASS' if ok else 'FAIL'}    {secs:5.1f}")
    failed = [r for r in rows if not r[1]]
    for name, _, _, out in failed:
        print(f"\n--- {name} (last 25 lines) ---\n" + "\n".join(out.splitlines()[-25:]))
    print(f"\n{len(rows) - len(failed)}/{len(rows)} checks passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
