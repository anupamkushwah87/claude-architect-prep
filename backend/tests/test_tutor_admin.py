"""AI tutor (with a fake Anthropic client — no network, no key) and the admin CMS."""
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.main import app
from app.routers.tutor import get_tutor_client
from conftest import register


class FakeTutorClient:
    """Mimics client.beta.messages.create(...) and records each request."""

    def __init__(self, reply: str = "A tool_result goes back in a user message.", stop_reason: str = "end_turn"):
        self.calls, self.reply, self.stop = [], reply, stop_reason
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(stop_reason=self.stop, content=[SimpleNamespace(type="text", text=self.reply)])


@pytest.fixture
def fake():
    f = FakeTutorClient()
    app.dependency_overrides[get_tutor_client] = lambda: f
    yield f
    app.dependency_overrides.pop(get_tutor_client, None)


def test_chat_uses_server_side_client_with_context_and_history(client, fake):
    h = register(client)
    r = client.post("/api/tutor/chat", json={"message": "Why one user message for tool results?",
                                            "lesson_slug": "agentic-loop", "mode": "simplify"}, headers=h)
    assert r.status_code == 200 and "tool_result" in r.json()["answer"]
    call = fake.calls[0]
    assert call["model"].startswith("claude-") and call["fallbacks"] == "default"
    assert "server-side-fallback-2026-07-01" in call["betas"] and "temperature" not in call
    assert "simpler language" in call["messages"][-1]["content"]
    client.post("/api/tutor/chat", json={"message": "And parallel calls?"}, headers=h)
    assert [m["role"] for m in fake.calls[1]["messages"]] == ["user", "assistant", "user"]   # history kept
    assert len(client.get("/api/tutor/history", headers=h).json()) == 4
    client.delete("/api/tutor/history", headers=h)
    assert client.get("/api/tutor/history", headers=h).json() == []


def test_explain_wrong_answer_includes_question_reference(client, fake):
    h = register(client)
    client.post("/api/tutor/chat", json={"message": "", "mode": "explain_wrong", "question_id": "D1-001",
                                         "selected": ["A"]}, headers=h)
    system = fake.calls[0]["system"]
    assert "D1-001" in system and "Learner selected: A" in system


def test_generated_question_is_validated(client, fake):
    h = register(client)
    q = {"scenario": "s", "stem": "Which?", "options": [{"key": k, "text": k, "why": "w"} for k in "ABCD"],
         "correct": "B", "explanation": "e", "trap": "t", "objective_id": "1.1", "difficulty": "medium"}
    fake.reply = json.dumps(q)
    r = client.post("/api/tutor/chat", json={"message": "agentic loops", "mode": "generate_question"}, headers=h)
    assert r.status_code == 200 and r.json()["question"]["correct"] == "B"
    assert fake.calls[-1]["output_config"]["format"]["type"] == "json_schema"
    fake.reply = json.dumps({**q, "correct": "Z"})
    assert client.post("/api/tutor/chat", json={"message": "x", "mode": "generate_question"},
                       headers=h).status_code == 502


def test_refusal_is_handled(client, fake):
    fake.stop = "refusal"
    r = client.post("/api/tutor/chat", json={"message": "hi"}, headers=register(client))
    assert r.status_code == 200 and "can't help" in r.json()["answer"]


def test_unconfigured_tutor_returns_503(client):
    def missing():
        raise HTTPException(503, "AI tutor is not configured on the server")
    app.dependency_overrides[get_tutor_client] = missing
    try:
        r = client.post("/api/tutor/chat", json={"message": "hi"}, headers=register(client))
        assert r.status_code == 503 and "not configured" in r.json()["detail"]
    finally:
        app.dependency_overrides.pop(get_tutor_client, None)


def test_empty_message_rejected(client, fake):
    assert client.post("/api/tutor/chat", json={"message": "  "}, headers=register(client)).status_code == 400


# ---------------------------------------------------------------- admin CMS
def test_admin_lesson_edit_keeps_required_sections(client, admin):
    l = client.get("/api/admin/lessons/agentic-loop", headers=admin).json()
    bad = {**l, "body_md": "## Simple explanation\nshort"}
    assert client.put("/api/admin/lessons/agentic-loop", json=bad, headers=admin).status_code == 400
    good = {**l, "title": l["title"] + " (edited)"}
    assert client.put("/api/admin/lessons/agentic-loop", json=good, headers=admin).status_code == 200
    again = client.get("/api/admin/lessons/agentic-loop", headers=admin).json()
    assert again["admin_edited"] and again["title"].endswith("(edited)")
    client.put("/api/admin/lessons/agentic-loop", json=l, headers=admin)          # restore


def test_admin_question_validation_and_create(client, admin):
    base = {"objective_id": "2.2", "difficulty": "medium", "qtype": "single", "scenario": "",
            "stem": "Which error category should a timeout get?",
            "options": [{"key": k, "text": f"opt {k}", "why": "because"} for k in "ABCD"],
            "correct": ["A"], "explanation": "Transient.", "trap": "Calling it permanent.", "active": False}
    assert client.post("/api/admin/questions", json={**base, "correct": ["Z"]}, headers=admin).status_code == 400
    assert client.post("/api/admin/questions", json={**base, "options": base["options"][:3]}, headers=admin).status_code == 400
    assert client.post("/api/admin/questions", json={**base, "qtype": "multi"}, headers=admin).status_code == 400
    assert client.post("/api/admin/questions", json={**base, "objective_id": "9.9"}, headers=admin).status_code == 400
    created = client.post("/api/admin/questions", json=base, headers=admin).json()
    assert created["id"].startswith("A2-") and created["active"] is False   # inactive: not served to learners


def test_admin_domain_weight_must_be_fraction(client, admin):
    assert client.put("/api/admin/domains/1", json={"name": "x", "weight": 27}, headers=admin).status_code == 400


def test_admin_objective_edit_sets_review_date(client, admin, user):
    obj = next(o for d in client.get("/api/blueprint").json() for o in d["objectives"] if o["id"] == "5.6") \
        if isinstance(client.get("/api/blueprint").json(), list) else None
    assert obj is not None
    body = {"title": obj["title"], "knowledge": obj.get("knowledge", []), "skills": obj.get("skills", []),
            "last_reviewed": "2026-12-12"}
    assert client.put("/api/admin/objectives/5.6", json=body, headers=admin).status_code == 200
    assert client.put("/api/admin/objectives/5.6", json=body, headers=user).status_code == 403
