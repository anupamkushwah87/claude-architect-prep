"""Test setup: a throw-away SQLite database and data dir, configured BEFORE the app is imported."""
import os
import sys
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="ccarf-test-")
os.environ["DATA_DIR"] = _TMP
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP}/test.db"
os.environ["JWT_SECRET"] = "test-secret-not-used-anywhere-else-0123456789"
os.environ.pop("ADMIN_EMAILS", None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:          # runs the lifespan -> creates tables and seeds content
        yield c


_counter = iter(range(10_000))


def register(client) -> dict:
    """Register a fresh user; returns Authorization headers."""
    return register_full(client)[0]


def register_full(client) -> tuple[dict, dict]:
    n = next(_counter)
    r = client.post("/api/auth/register", json={"email": f"user{n}@example.com", "password": "correct-horse-1",
                                               "name": f"User {n}"})
    assert r.status_code == 200, r.text
    data = r.json()
    return {"Authorization": f"Bearer {data['token']}"}, data["user"]


@pytest.fixture(scope="session")
def admin(client):
    h, u = register_full(client)          # the first user becomes admin when ADMIN_EMAILS is empty
    assert u["is_admin"]
    return h


@pytest.fixture
def user(client, admin):                  # depends on admin so the admin is always registered first
    h, u = register_full(client)
    assert not u["is_admin"]
    return h
