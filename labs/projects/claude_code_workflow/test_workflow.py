"""Checks that the Claude Code configuration of sample_app is valid and behaves as documented."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import check_claude_md
import check_skills
import review_pr
from rules_for import rules_for

HERE = Path(__file__).resolve().parent
APP = HERE / "sample_app"
HOOKS = APP / ".claude" / "hooks"


def run_hook(script: str, event: dict) -> tuple[int, str]:
    p = subprocess.run([sys.executable, str(HOOKS / script)], input=json.dumps(event), capture_output=True, text=True, encoding="utf-8")
    return p.returncode, p.stderr


def test_sample_app_tests_pass():
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=APP,
                       capture_output=True, text=True, encoding="utf-8")
    assert p.returncode == 0, p.stdout + p.stderr


def test_settings_are_valid_and_safe():
    s = json.loads((APP / ".claude" / "settings.json").read_text(encoding="utf-8"))
    assert "Bash(git push:*)" in s["permissions"]["deny"] and "Read(./.env)" in s["permissions"]["deny"]
    for event in s["hooks"].values():
        for group in event:
            for h in group["hooks"]:
                script = h["command"].split("/.claude/hooks/")[1]
                assert (HOOKS / script).exists()


@pytest.mark.parametrize("rel,code", [
    (".env", 2), ("config/.env.prod", 2), ("db/migrations/001_init.sql", 2), ("db/migrations/2_fix.sql", 2),
    ("db/migrations/002_add_partner_id.sql", 0), ("app/pricing.py", 0)])
def test_guard_files_hook(rel, code):
    rc, err = run_hook("guard_files.py", {"tool_name": "Edit", "cwd": "/repo",
                                          "tool_input": {"file_path": f"/repo/{rel}"}})
    assert rc == code and (bool(err) == (code == 2))


def test_money_hook_flags_float_money(tmp_path):
    (tmp_path / "app").mkdir()
    bad = tmp_path / "app" / "x.py"
    bad.write_text("def f(v):\n    total = float(v)\n    return total\n", encoding="utf-8")
    rc, err = run_hook("check_money.py", {"cwd": str(tmp_path), "tool_input": {"file_path": str(bad)}})
    assert rc == 2 and "line(s) [2]" in err
    rc, _ = run_hook("check_money.py", {"cwd": str(APP), "tool_input": {"file_path": str(APP / "app" / "pricing.py")}})
    assert rc == 0


def test_path_rules_load_only_where_relevant(tmp_path):
    assert rules_for(APP, "tests/test_pricing.py") == ["testing.md"]
    assert rules_for(APP, "app/api/orders.py") == []
    repo = tmp_path / "r"
    shutil.copytree(APP / ".claude", repo / ".claude")          # the lesson-22 exercise, solved
    (repo / ".claude/rules/api.md").write_text('---\npaths: ["app/api/**/*.py"]\n---\nValidate with Pydantic.\n', encoding="utf-8")
    (repo / ".claude/rules/migrations.md").write_text('---\npaths:\n  - "**/migrations/*.sql"\n---\nNeed -- down:\n', encoding="utf-8")
    assert rules_for(repo, "app/api/orders.py") == ["api.md"]
    assert rules_for(repo, "db/migrations/001_init.sql") == ["migrations.md"]


def test_skills_and_agents_follow_house_rules(tmp_path):
    assert check_skills.check_skills(APP) == []
    bad = tmp_path / ".claude" / "skills" / "deploy"
    bad.mkdir(parents=True)
    (bad / "SKILL.md").write_text("---\nname: deploy\ndescription: deploys\nallowed-tools: Bash\n---\nx\n", encoding="utf-8")
    (tmp_path / ".claude" / "agents").mkdir()
    (tmp_path / ".claude/agents/r.md").write_text("---\nname: r\ndescription: read-only reviewer\ntools: Read, Edit\n---\nYou cannot edit.\n", encoding="utf-8")
    problems = "\n".join(check_skills.check_skills(tmp_path))
    assert "too short" in problems and "unrestricted Bash" in problems and "read-only" in problems


def test_claude_md_hierarchy(tmp_path):
    assert check_claude_md.check_repo(APP) == []
    (tmp_path / "CLAUDE.md").write_text("See @docs/missing.md\n", encoding="utf-8")
    problems = check_claude_md.check_repo(tmp_path)
    assert any("broken import" in p for p in problems) and any("tests" in p for p in problems)


def test_ci_review_offline_pipeline():
    diff = (HERE / "ci" / "sample.diff").read_text(encoding="utf-8")
    raw = review_pr.findings_from(json.loads((HERE / "ci" / "recorded_output.json").read_text(encoding="utf-8")))
    kept, dropped = review_pr.evidence_in_diff(raw, diff)
    assert [f["category"] for f in dropped] == ["security"]               # hallucinated SQL injection
    new, dup = review_pr.dedupe(kept, json.loads((HERE / "ci" / "prior_findings.json").read_text(encoding="utf-8")))
    assert len(new) == 4 and len(dup) == 1
    notes = review_pr.annotate(new)
    assert notes[0].startswith("::error file=db/migrations/001_init.sql") and notes[-1].startswith("::notice::1 minor")


def test_review_schema_is_strict():
    item = review_pr.SCHEMA["properties"]["findings"]["items"]
    assert item["additionalProperties"] is False and "evidence" in item["required"]


def test_workflow_uses_secret_and_read_only_tools():
    wf = (HERE / ".github" / "workflows" / "claude-review.yml").read_text(encoding="utf-8")
    assert "secrets.ANTHROPIC_API_KEY" in wf and "sk-ant" not in wf
    assert '"--allowedTools", "Read,Grep,Glob"' in (HERE / "ci" / "review_pr.py").read_text(encoding="utf-8")
