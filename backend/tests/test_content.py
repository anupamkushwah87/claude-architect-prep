import re
"""Content completeness: the acceptance criteria of the specification, checked on the seeded database."""
from collections import Counter

from app.content_loader import REQUIRED_SECTIONS as REQUIRED_HEADINGS


def test_blueprint_weights(client):
    bp = client.get("/api/blueprint").json()
    bp = {"domains": bp} if isinstance(bp, list) else bp
    weights = {d["id"]: d["weight"] for d in bp["domains"]}
    assert weights == {1: 27, 2: 18, 3: 20, 4: 20, 5: 15} or weights == {1: .27, 2: .18, 3: .20, 4: .20, 5: .15}
    assert sum(len(d["objectives"]) for d in bp["domains"]) == 30


def test_admin_coverage_has_no_problems(client, admin):
    cov = client.get("/api/admin/coverage", headers=admin).json()
    assert cov["problems"] == [], cov["problems"]
    assert cov["total_questions"] >= 500 and cov["total_lessons"] == 40
    assert all(r["lessons"] and r["questions"] >= 10 for r in cov["objectives"])


def test_fourteen_days_each_with_lab_and_assessment(client, user):
    days = client.get("/api/days", headers=user).json()
    assert len(days) == 14
    for d in days:
        detail = client.get(f"/api/days/{d['id']}", headers=user).json()
        assert detail["lab"] and detail["lab"]["path"]
        a = client.get(f"/api/days/{d['id']}/assessment", headers=user).json()
        assert 15 <= len(a["questions"]) <= 20, (d["id"], len(a["questions"]))


def test_every_lesson_has_required_sections_and_no_placeholders(client, admin):
    lessons = client.get("/api/lessons", headers=admin).json()
    assert len(lessons) == 40
    for l in lessons:
        body = client.get(f"/api/admin/lessons/{l['slug']}", headers=admin).json()["body_md"]
        for h in REQUIRED_HEADINGS:
            assert f"## {h}" in body, (l["slug"], h)
        assert not re.search(r"\bTODO\b|\bTBD\b|(?i:lorem ipsum|coming soon|content goes here)", body), l["slug"]


def test_question_bank_shape(client, user):
    r = client.get("/api/questions", params={"limit": 100}, headers=user).json()
    assert r["total"] >= 500
    seen = Counter()
    offset = 0
    while offset < r["total"]:
        page = client.get("/api/questions", params={"limit": 100, "offset": offset}, headers=user).json()["items"]
        for q in page:
            assert len(q["options"]) >= 4
            seen[q["difficulty"]] += 1
        offset += 100
    assert set(seen) == {"easy", "medium", "hard"}


def test_lab_files_referenced_by_days_exist(client, user):
    for lab in client.get("/api/labs", headers=user).json():
        r = client.get("/api/source", params={"path": lab["path"]}, headers=user)
        assert r.status_code == 200, lab["path"]


def test_six_projects_render_with_required_sections(client, user):
    projects = client.get("/api/projects", headers=user).json()
    assert len(projects) == 6
    for p in projects:
        d = client.get(f"/api/projects/{p['slug']}", headers=user).json()
        for h in ("Business problem", "Requirements", "Architecture", "Components", "Installation", "Configuration",
                  "Sample input and output", "Testing", "Troubleshooting", "Exam objectives covered"):
            assert h in d["readme_html"], (p["slug"], h)
        assert any(f.endswith(".py") for f in d["files"]) and not any(f.endswith(".db") for f in d["files"])
