"""Formats d'entrée et de sortie de l'API."""

from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.data.models import User, UserSettings

THEMES = ["daily", "travel", "work", "business", "finance", "tech", "abroad", "exams"]


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class EmailIn(BaseModel):
    email: EmailStr


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=10, max_length=200)


class CreateUserIn(BaseModel):
    email: EmailStr
    first_name: str = Field(default="", max_length=100)
    native_language: str = Field(default="fr", max_length=10)


class PasskeyVerifyIn(BaseModel):
    challenge_id: str
    credential: dict
    name: str = Field(default="", max_length=100)


class ChallengeIn(BaseModel):
    challenge_id: str
    credential: dict


class SettingsPatch(BaseModel):
    explanation_lang: Literal["en", "fr"] | None = None
    accent: Literal["us", "uk"] | None = None
    themes: list[Literal["daily", "travel", "work", "business", "finance", "tech", "abroad", "exams"]] | None = Field(
        default=None, max_length=3
    )
    formality: Literal["formal", "neutral"] | None = None
    auto_read: bool | None = None
    read_explanations: bool | None = None
    voice_rate: float | None = Field(default=None, ge=0.5, le=2.0)
    pronunciation_rate: float | None = Field(default=None, ge=0.5, le=2.0)
    session_minutes: int | None = Field(default=None, ge=5, le=60)
    hands_free: bool | None = None
    silence_seconds: float | None = Field(default=None, ge=1.0, le=4.0)
    stats_consent: bool | None = None


def user_view(u: User) -> dict:
    return {
        "id": u.id,
        "email": u.email,
        "first_name": u.first_name,
        "role": u.role,
        "status": u.status,
        "native_language": u.native_language,
        "created_at": u.created_at.isoformat(),
        "activated_at": u.activated_at.isoformat() if u.activated_at else None,
        "passkeys": len(u.passkeys),
    }


def settings_view(s: UserSettings) -> dict:
    return {
        "explanation_lang": s.explanation_lang,
        "accent": s.accent,
        "themes": s.themes,
        "formality": s.formality,
        "auto_read": s.auto_read,
        "read_explanations": s.read_explanations,
        "voice_rate": s.voice_rate,
        "pronunciation_rate": s.pronunciation_rate,
        "session_minutes": s.session_minutes,
        "hands_free": s.hands_free,
        "silence_seconds": s.silence_seconds,
        "stats_consent": s.stats_consent,
        "monthly_budget_usd": s.monthly_budget_usd,
        "onboarding_done": s.explanation_lang is not None and s.accent is not None and bool(s.themes),
    }


def session_view(user: User, tokens, password: str | None = None) -> dict:
    out = {"access_token": tokens.access_token, "refresh_token": tokens.refresh_token, "user": user_view(user)}
    if password is not None:
        out["password"] = password
    return out
