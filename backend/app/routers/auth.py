from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import create_token, get_current_user, hash_password, verify_password
from ..config import ADMIN_EMAILS
from ..db import get_db
from ..models import User

router = APIRouter(prefix="/api", tags=["auth"])


class RegisterIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=8, max_length=200)
    name: str = Field(default="", max_length=120)
    experience_level: str = "beginner"
    daily_minutes: int = Field(default=120, ge=30, le=480)


class LoginIn(BaseModel):
    email: str
    password: str


class SettingsIn(BaseModel):
    name: str | None = None
    experience_level: str | None = None
    daily_minutes: int | None = Field(default=None, ge=30, le=480)


def user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "name": u.name, "is_admin": u.is_admin,
            "experience_level": u.experience_level, "daily_minutes": u.daily_minutes,
            "resume_path": u.resume_path}


@router.post("/auth/register")
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    if "@" not in email:
        raise HTTPException(400, "Please enter a valid e-mail address.")
    if db.query(User).filter_by(email=email).first():
        raise HTTPException(409, "An account with this e-mail already exists.")
    if body.experience_level not in ("beginner", "intermediate", "advanced"):
        raise HTTPException(400, "experience_level must be beginner, intermediate or advanced")
    first_user = db.query(User).count() == 0
    user = User(email=email, name=body.name.strip(), password_hash=hash_password(body.password),
                experience_level=body.experience_level, daily_minutes=body.daily_minutes,
                is_admin=(email in ADMIN_EMAILS) or (first_user and not ADMIN_EMAILS))
    db.add(user)
    db.commit()
    return {"token": create_token(user), "user": user_out(user)}


@router.post("/auth/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter_by(email=body.email.strip().lower()).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Wrong e-mail or password.")
    return {"token": create_token(user), "user": user_out(user)}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return user_out(user)


@router.put("/me/settings")
def update_settings(body: SettingsIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.name is not None:
        user.name = body.name.strip()[:120]
    if body.experience_level is not None:
        if body.experience_level not in ("beginner", "intermediate", "advanced"):
            raise HTTPException(400, "Invalid experience level")
        user.experience_level = body.experience_level
    if body.daily_minutes is not None:
        user.daily_minutes = body.daily_minutes
    db.add(user)
    db.commit()
    return user_out(user)
