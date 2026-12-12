import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_health(client):
    assert client.get("/api/health").json() == {"ok": True}


def test_register_login_me(client, admin):
    r = client.post("/api/auth/register", json={"email": "Learner@Example.com", "password": "longenough1"})
    assert r.status_code == 200
    assert client.post("/api/auth/register", json={"email": "learner@example.com", "password": "longenough1"}).status_code == 409
    assert client.post("/api/auth/login", json={"email": "learner@example.com", "password": "wrong-pass"}).status_code == 401
    tok = client.post("/api/auth/login", json={"email": "learner@example.com", "password": "longenough1"}).json()["token"]
    me = client.get("/api/me", headers={"Authorization": f"Bearer {tok}"}).json()
    assert me["email"] == "learner@example.com" and me["is_admin"] is False


def test_short_password_rejected(client):
    assert client.post("/api/auth/register", json={"email": "a@b.co", "password": "short"}).status_code == 422


def test_protected_endpoints_need_a_token(client):
    for path in ("/api/days", "/api/questions", "/api/exams", "/api/analytics/dashboard", "/api/flashcards/decks"):
        assert client.get(path).status_code == 401
    assert client.get("/api/days", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401


def test_admin_only(client, user, admin):
    assert client.get("/api/admin/stats", headers=user).status_code == 403
    assert client.get("/api/admin/stats", headers=admin).status_code == 200


def test_settings_update(client, user):
    r = client.put("/api/me/settings", json={"experience_level": "advanced", "daily_minutes": 90}, headers=user)
    assert r.status_code == 200
    me = client.get("/api/me", headers=user).json()
    assert me["experience_level"] == "advanced" and me["daily_minutes"] == 90


def test_no_secrets_in_frontend():
    for f in (ROOT / "frontend").rglob("*"):
        if f.is_file():
            text = f.read_text(errors="ignore")
            assert not re.search(r"sk-ant-[A-Za-z0-9]", text), f
            assert not re.search(r"ANTHROPIC_API_KEY\s*=\s*['\"]?[A-Za-z0-9]", text), f    # setup hint text is fine
            assert "x-api-key" not in text.lower() and "api.anthropic.com" not in text, f   # browser never calls the API


def test_source_viewer_cannot_escape_labs(client, user):
    ok = client.get("/api/source", params={"path": "labs/daily/day01_first_call.py"}, headers=user)
    assert ok.status_code == 200 and "messages.create" in ok.json()["content"]
    for bad in ("backend/app/config.py", "labs/../backend/app/config.py", "/etc/passwd", "data/.jwt_secret"):
        assert client.get("/api/source", params={"path": bad}, headers=user).status_code == 404


def test_revision_doc_path_traversal(client, user):
    assert client.get("/api/revision/..%2Fprojects", headers=user).status_code == 404
    names = [d["name"] for d in client.get("/api/revision", headers=user).json()]
    assert len(names) == 8 and client.get(f"/api/revision/{names[0]}", headers=user).status_code == 200
