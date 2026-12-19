import os
import re

import pytest

ADMIN = "admin@example.com"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_EMAIL", ADMIN)
    monkeypatch.setenv("JWT_SECRET", "x" * 48)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path}/test.db")
    monkeypatch.setenv("CLIENT_URL", "https://client.test/app/")
    monkeypatch.setenv("CLIENT_ORIGINS", "https://client.test, http://localhost:5173")
    monkeypatch.setenv("SMTP_HOST", "")
    monkeypatch.setenv("SERVER_PUBLIC_URL", "")
    # Les tests n'utilisent jamais le fichier .env de la machine
    from app.config import Settings

    monkeypatch.setitem(Settings.model_config, "env_file", None)

    from app.config import get_settings

    get_settings.cache_clear()

    sent: list[dict] = []
    import app.api.routes_admin as ra
    import app.api.routes_auth as rau

    def fake_send(to, subject, body):
        sent.append({"to": to, "subject": subject, "body": body})

    monkeypatch.setattr(ra, "send_mail", fake_send)
    monkeypatch.setattr(rau, "send_mail", fake_send)

    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app()) as c:
        c.sent = sent
        yield c
    get_settings.cache_clear()


def token_from_link(link: str, kind: str) -> str:
    m = re.search(rf"#{kind}=([A-Za-z0-9_-]+)", link)
    assert m, link
    return m.group(1)


def admin_invite_link(c) -> str:
    """Régénère un lien d'invitation admin (celui du démarrage n'est qu'écrit dans le journal)."""
    from app.auth import service
    from app.data import db as database
    from app.data.models import User
    from sqlalchemy import select

    with next(database.get_db()) as db:
        user = db.scalar(select(User).where(User.email == ADMIN))
        link = service.create_invite_link(db, user)
        db.commit()
    return link


def login_admin(c) -> dict:
    tok = token_from_link(admin_invite_link(c), "invite")
    r = c.post("/api/v1/auth/invite/accept", json={"token": tok})
    assert r.status_code == 200, r.text
    return r.json()


def auth(session: dict) -> dict:
    return {"Authorization": f"Bearer {session['access_token']}"}
