"""Runtime configuration, read from environment variables.

Nothing secret is ever sent to the browser: the Anthropic credential is used only by
routers/tutor.py on the server.
"""
import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]          # repository root
CONTENT_DIR = Path(os.getenv("CONTENT_DIR", ROOT / "content"))
FRONTEND_DIR = Path(os.getenv("FRONTEND_DIR", ROOT / "frontend"))
DATA_DIR = Path(os.getenv("DATA_DIR", ROOT / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA_DIR / 'app.db'}")


def _jwt_secret() -> str:
    """Use JWT_SECRET if set; otherwise create one random secret and keep it in data/."""
    if os.getenv("JWT_SECRET"):
        return os.environ["JWT_SECRET"]
    path = DATA_DIR / ".jwt_secret"
    if not path.exists():
        path.write_text(secrets.token_urlsafe(48), encoding="utf-8")
        path.chmod(0o600)
    return path.read_text(encoding="utf-8").strip()


JWT_SECRET = _jwt_secret()
JWT_TTL_HOURS = int(os.getenv("JWT_TTL_HOURS", "168"))

# Comma-separated e-mails that become admins on registration.
# If empty, the very first registered user becomes admin (handy for local use).
ADMIN_EMAILS = {e.strip().lower() for e in os.getenv("ADMIN_EMAILS", "").split(",") if e.strip()}

TUTOR_MODEL = os.getenv("TUTOR_MODEL", "claude-opus-5-5")
TUTOR_EFFORT = os.getenv("TUTOR_EFFORT", "medium")
TUTOR_MAX_HISTORY = int(os.getenv("TUTOR_MAX_HISTORY", "12"))

EXAM_QUESTIONS = 60
EXAM_MINUTES = 120
SCALED_PASS_REFERENCE = 720
