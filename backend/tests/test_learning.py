"""Practice, exams, flashcards, progress and analytics."""
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import ExamAttempt, Question, utcnow
from app.readiness import domain_quotas, readiness_label
from conftest import register


def correct_keys(qids: list[str]) -> dict[str, list[str]]:
    with SessionLocal() as db:
        return {q.id: q.correct for q in db.scalars(select(Question).where(Question.id.in_(qids)))}


def wrong_keys(qid: str) -> list[str]:
    with SessionLocal() as db:
        q = db.get(Question, qid)
        return [next(o["key"] for o in q.options if o["key"] not in q.correct)]


# ---------------------------------------------------------------- practice
def test_answers_hidden_until_answered(client, user):
    q = client.get("/api/questions", params={"limit": 1}, headers=user).json()["items"][0]
    assert "correct" not in q and all("why_html" not in o for o in q["options"])
    before = client.get(f"/api/questions/{q['id']}", headers=user).json()
    assert "correct" not in before and "explanation_html" not in before
    r = client.post(f"/api/questions/{q['id']}/answer", json={"selected": wrong_keys(q["id"])}, headers=user).json()
    assert r["is_correct"] is False and r["question"]["correct"] and r["question"]["explanation_html"]
    after = client.get(f"/api/questions/{q['id']}", headers=user).json()
    assert "correct" in after and after["last_attempt"]["is_correct"] is False


def test_multi_response_needs_exact_set(client, user):
    q = client.get("/api/questions", params={"qtype": "multi", "limit": 1}, headers=user).json()["items"][0]
    keys = correct_keys([q["id"]])[q["id"]]
    assert q["select_count"] == len(keys) >= 2
    partial = client.post(f"/api/questions/{q['id']}/answer", json={"selected": keys[:1]}, headers=user).json()
    full = client.post(f"/api/questions/{q['id']}/answer", json={"selected": keys}, headers=user).json()
    assert partial["is_correct"] is False and full["is_correct"] is True


def test_practice_endpoint_refuses_mock_context(client, user):
    qid = client.get("/api/questions", params={"limit": 1}, headers=user).json()["items"][0]["id"]
    assert client.post(f"/api/questions/{qid}/answer", json={"selected": ["A"], "context": "mock:1"},
                       headers=user).status_code == 400


def test_filters_and_status(client, user):
    r = client.get("/api/questions", params={"domain": 3, "difficulty": "hard", "limit": 100}, headers=user).json()
    assert r["total"] > 0 and all(q["domain_id"] == 3 and q["difficulty"] == "hard" for q in r["items"])
    obj = client.get("/api/questions", params={"objective": "2.2", "limit": 100}, headers=user).json()
    assert obj["total"] >= 10 and {q["objective_id"] for q in obj["items"]} == {"2.2"}


def test_lesson_quiz_is_on_lesson_objectives(client, user):
    lesson = client.get("/api/lessons", headers=user).json()[0]
    quiz = client.get(f"/api/lessons/{lesson['slug']}/quiz", headers=user).json()
    assert len(quiz) == 5 and all(q["objective_id"] in lesson["objectives"] for q in quiz)


def test_day_assessment_pass_records_completion(client):
    h = register(client)
    a = client.get("/api/days/1/assessment", headers=h).json()
    ids = [q["id"] for q in a["questions"]]
    keys = correct_keys(ids)
    r = client.post("/api/days/1/assessment", json={"answers": keys}, headers=h).json()
    assert r["passed"] and r["score"] == 1.0 and len(r["review"]) == len(ids)
    r2 = client.post("/api/days/1/assessment", json={"answers": {}}, headers=h).json()
    assert r2["score"] == 0
    days = {d["id"]: d for d in client.get("/api/days", headers=h).json()}
    assert days[1]["assessment"]["passed"] is True          # best score is kept


# ---------------------------------------------------------------- exams
def test_exam_catalogue_and_quotas(client, user):
    r = client.get("/api/exams", headers=user).json()
    assert [e["key"] for e in r["exams"]] == ["mock-1", "mock-2", "mock-3", "mock-4", "random"]
    assert r["format"]["questions"] == 60 and r["format"]["minutes"] == 120
    assert sum(r["format"]["quotas"].values()) == 60 and "720" in r["format"]["disclaimer"]
    assert domain_quotas({1: .27, 2: .18, 3: .20, 4: .20, 5: .15}, 60) == {1: 16, 2: 11, 3: 12, 4: 12, 5: 9}


def test_fixed_mocks_are_disjoint_and_follow_weights(client):
    h = register(client)
    seen: list[set] = []
    for n in range(1, 5):
        att = client.post(f"/api/exams/mock-{n}/start", headers=h).json()
        data = client.get(f"/api/exams/attempts/{att['attempt_id']}", headers=h).json()
        ids = [q["id"] for q in data["questions"]]
        assert len(ids) == 60 == len(set(ids))
        by_dom = {d: sum(q["domain_id"] == d for q in data["questions"]) for d in range(1, 6)}
        assert by_dom == {1: 16, 2: 11, 3: 12, 4: 12, 5: 9}
        assert all("correct" not in q for q in data["questions"])        # hidden while in progress
        assert all(not (set(ids) & s) for s in seen)
        seen.append(set(ids))
        client.post(f"/api/exams/attempts/{att['attempt_id']}/submit", headers=h)


def test_exam_flow_scoring_and_report(client):
    h = register(client)
    att = client.post("/api/exams/mock-2/start", headers=h).json()["attempt_id"]
    assert client.post("/api/exams/random/start", headers=h).json() == {"attempt_id": att, "resumed": True}
    ids = [q["id"] for q in client.get(f"/api/exams/attempts/{att}", headers=h).json()["questions"]]
    keys = correct_keys(ids)
    for qid in ids[:45]:
        client.put(f"/api/exams/attempts/{att}/answer", json={"question_id": qid, "selected": keys[qid]}, headers=h)
    client.put(f"/api/exams/attempts/{att}/answer", json={"question_id": ids[0], "selected": keys[ids[0]],
                                                        "flagged": True}, headers=h)
    assert client.put(f"/api/exams/attempts/{att}/answer", json={"question_id": "D1-999", "selected": []},
                      headers=h).status_code == 400
    res = client.post(f"/api/exams/attempts/{att}/submit", headers=h).json()
    r = res["result"]
    assert res["status"] == "submitted" and r["correct"] == 45 and r["unanswered"] == 15 and r["percent"] == 0.75
    assert r["auto_submitted"] is False and r["scaled_pass_reference"] == 720
    assert "cannot be converted" in r["disclaimer"] and "720" not in r["verdict"]
    assert set(r["domain_scores"]) == {"1", "2", "3", "4", "5"}
    assert all("correct" in q for q in res["questions"]) and res["flagged"] == [ids[0]]
    other = register(client)
    assert client.get(f"/api/exams/attempts/{att}", headers=other).status_code == 404


def test_deadline_auto_submits(client):
    h = register(client)
    att = client.post("/api/exams/mock-3/start", headers=h).json()["attempt_id"]
    data = client.get(f"/api/exams/attempts/{att}", headers=h).json()
    assert 7100 <= data["remaining_seconds"] <= 7200
    with SessionLocal() as db:                                   # fast-forward the clock past the deadline
        a = db.get(ExamAttempt, att)
        a.started_at -= timedelta(minutes=121)
        a.deadline_at = utcnow() - timedelta(minutes=1)
        db.commit()
    qid = data["questions"][0]["id"]
    assert client.put(f"/api/exams/attempts/{att}/answer", json={"question_id": qid, "selected": ["A"]},
                      headers=h).status_code == 409
    done = client.get(f"/api/exams/attempts/{att}", headers=h).json()
    assert done["status"] == "submitted" and done["result"]["auto_submitted"] is True
    assert done["result"]["time_used_seconds"] <= 120 * 60


# ---------------------------------------------------------------- flashcards
def test_flashcards_sm2(client):
    h = register(client)
    decks = client.get("/api/flashcards/decks", headers=h).json()
    assert sum(d["total"] for d in decks) >= 150 and all(d["due"] == d["total"] for d in decks)
    card = client.get("/api/flashcards/due", params={"limit": 1}, headers=h).json()[0]
    intervals = [client.post(f"/api/flashcards/{card['id']}/review", json={"grade": 5}, headers=h).json()["interval_days"]
                 for _ in range(3)]
    assert intervals[:2] == [1, 6] and intervals[2] > 6
    assert card["id"] not in [c["id"] for c in client.get("/api/flashcards/due", params={"limit": 100}, headers=h).json()]
    lapse = client.post(f"/api/flashcards/{card['id']}/review", json={"grade": 1}, headers=h).json()
    assert lapse["interval_days"] == 0
    assert client.post(f"/api/flashcards/{card['id']}/review", json={"grade": 9}, headers=h).status_code == 422


# ---------------------------------------------------------------- progress & analytics
def test_progress_and_resume(client):
    h = register(client)
    assert client.post("/api/progress/complete", json={"kind": "lesson", "ref": "llms-and-agents"}, headers=h).json()["ok"]
    assert client.post("/api/progress/complete", json={"kind": "bogus", "ref": "x"}, headers=h).status_code == 400
    client.post("/api/progress/heartbeat", json={"seconds": 120, "path": "#/lesson/llms-and-agents"}, headers=h)
    client.post("/api/progress/heartbeat", json={"seconds": 60, "path": "#/exam/5"}, headers=h)   # not a resume target
    d = client.get("/api/analytics/dashboard", headers=h).json()
    assert d["user"]["resume_path"] == "#/lesson/llms-and-agents"
    assert d["study_minutes_total"] == 3 and d["streak_days"] == 1 and d["units"]["done"] == 1
    assert client.post("/api/progress/heartbeat", json={"seconds": 9999}, headers=h).status_code == 422


def test_new_user_dashboard_is_honest(client):
    h = register(client)
    d = client.get("/api/analytics/dashboard", headers=h).json()
    assert d["completion_percent"] == 0 and d["questions_answered"] == 0 and d["overall_accuracy"] is None
    assert d["readiness"]["level"] == "insufficient" and d["weighted_accuracy"] is None


def test_dashboard_reflects_real_answers(client):
    h = register(client)
    qs = client.get("/api/questions", params={"limit": 100}, headers=h).json()["items"][:10]
    keys = correct_keys([q["id"] for q in qs])
    for i, q in enumerate(qs):
        sel = keys[q["id"]] if i < 7 else wrong_keys(q["id"])
        client.post(f"/api/questions/{q['id']}/answer", json={"selected": sel}, headers=h)
    d = client.get("/api/analytics/dashboard", headers=h).json()
    assert d["questions_answered"] == 10 and d["overall_accuracy"] == 0.7
    assert d["readiness"]["level"] == "insufficient"          # 10 answers is not evidence of readiness


@pytest.mark.parametrize("args,level", [
    ((0.9, 30, 0, None, 0.9), "insufficient"),
    ((0.9, 300, 2, 0.85, 0.7), "strong"),
    ((0.8, 300, 0, None, 0.7), "approaching"),
    ((0.65, 300, 0, None, 0.5), "developing"),
    ((0.4, 300, 0, None, 0.3), "early")])
def test_readiness_never_claims_a_scaled_score(args, level):
    r = readiness_label(*args)
    assert r["level"] == level
    if level != "insufficient":
        assert "NOT converted" in r["message"] and "guarantee" not in r["message"].lower()
