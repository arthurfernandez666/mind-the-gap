"""Logique des comptes : invitations, mots de passe générés, sessions, réinitialisation."""

from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import quote

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.auth import security
from app.config import get_settings
from app.data.models import AdminAudit, AuthToken, LoginAttempt, Password, User, UserSettings


class AuthError(Exception):
    """Erreur présentable à l'utilisateur (code court + message)."""

    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass
class SessionTokens:
    access_token: str
    refresh_token: str


def normalize_email(email: str) -> str:
    return email.strip().lower()


# ---------- jetons opaques ----------

def _client_link(kind: str, raw: str) -> str:
    s = get_settings()
    link = f"{s.client_url}#{kind}={raw}"
    if s.server_public_url:
        link += f"&server={quote(s.server_public_url.rstrip('/'), safe='')}"
    return link


def _issue_token(db: Session, user: User, kind: str, lifetime: timedelta) -> str:
    raw = security.new_opaque_token()
    db.add(
        AuthToken(
            user_id=user.id,
            kind=kind,
            token_hash=security.hash_token(raw),
            expires_at=security.utcnow() + lifetime,
        )
    )
    return raw


def _consume_token(db: Session, raw: str, kind: str) -> AuthToken:
    tok = db.scalar(select(AuthToken).where(AuthToken.token_hash == security.hash_token(raw), AuthToken.kind == kind))
    if tok is None:
        raise AuthError("invalid_link", "Ce lien n'est pas valide.", 400)
    if tok.used_at is not None:
        if kind == "refresh":
            # Réutilisation d'un jeton déjà échangé : possible vol, on ferme toutes les sessions
            revoke_sessions(db, tok.user_id)
            db.commit()
        raise AuthError("used_link", "Ce lien a déjà été utilisé.", 400)
    if security.aware(tok.expires_at) < security.utcnow():
        raise AuthError("expired_link", "Ce lien a expiré.", 400)
    tok.used_at = security.utcnow()
    return tok


def _invalidate_tokens(db: Session, user_id: str, kind: str) -> None:
    db.execute(
        update(AuthToken)
        .where(AuthToken.user_id == user_id, AuthToken.kind == kind, AuthToken.used_at.is_(None))
        .values(used_at=security.utcnow())
    )


def revoke_sessions(db: Session, user_id: str) -> None:
    _invalidate_tokens(db, user_id, "refresh")


def start_session(db: Session, user: User) -> SessionTokens:
    s = get_settings()
    refresh = _issue_token(db, user, "refresh", timedelta(days=s.refresh_token_days))
    return SessionTokens(security.create_access_token(user.id, user.role), refresh)


def _set_new_password(db: Session, user: User) -> str:
    pwd = security.generate_password()
    if user.password is None:
        user.password = Password(hash=security.hash_password(pwd))
    else:
        user.password.hash = security.hash_password(pwd)
        user.password.generated_at = security.utcnow()
    return pwd


# ---------- création et invitation ----------

def ensure_settings(db: Session, user: User) -> UserSettings:
    if user.settings is None:
        user.settings = UserSettings()
        db.flush()
    return user.settings


def create_user(db: Session, email: str, first_name: str = "", native_language: str = "fr", role: str = "user") -> User:
    email = normalize_email(email)
    if db.scalar(select(User).where(User.email == email)):
        raise AuthError("email_taken", "Un compte existe déjà avec cet e-mail.", 409)
    user = User(email=email, first_name=first_name.strip(), native_language=native_language, role=role)
    db.add(user)
    db.flush()
    ensure_settings(db, user)
    return user


def create_invite_link(db: Session, user: User) -> str:
    if user.status != "invited":
        raise AuthError("already_active", "Ce compte est déjà activé : utilisez la réinitialisation.", 409)
    s = get_settings()
    _invalidate_tokens(db, user.id, "invite")
    raw = _issue_token(db, user, "invite", timedelta(hours=s.invite_token_hours))
    return _client_link("invite", raw)


def accept_invite(db: Session, raw: str) -> tuple[User, str, SessionTokens]:
    tok = _consume_token(db, raw, "invite")
    user = tok.user
    if user.status != "invited":
        raise AuthError("already_active", "Ce compte est déjà activé.", 409)
    user.status = "active"
    user.activated_at = security.utcnow()
    pwd = _set_new_password(db, user)
    ensure_settings(db, user)
    tokens = start_session(db, user)
    db.commit()
    return user, pwd, tokens


# ---------- connexion ----------

def _too_many_attempts(db: Session, email: str) -> bool:
    s = get_settings()
    since = security.utcnow() - timedelta(minutes=s.login_window_minutes)
    failures = db.scalar(
        select(func.count())
        .select_from(LoginAttempt)
        .where(LoginAttempt.email == email, LoginAttempt.success.is_(False), LoginAttempt.at >= since)
    )
    return (failures or 0) >= s.login_max_attempts


def login(db: Session, email: str, password: str) -> tuple[User, SessionTokens]:
    email = normalize_email(email)
    if _too_many_attempts(db, email):
        raise AuthError("too_many_attempts", "Trop de tentatives. Réessaie dans quelques minutes.", 429)
    user = db.scalar(select(User).where(User.email == email))
    ok = security.verify_password(password, user.password.hash if user and user.password else None)
    db.add(LoginAttempt(email=email, success=bool(ok and user)))
    if not ok or user is None:
        db.commit()
        raise AuthError("bad_credentials", "E-mail ou mot de passe incorrect.", 401)
    if user.status != "active":
        db.commit()
        raise AuthError("account_disabled", "Ce compte est désactivé.", 403)
    tokens = start_session(db, user)
    db.commit()
    return user, tokens


def refresh_session(db: Session, raw: str) -> tuple[User, SessionTokens]:
    tok = _consume_token(db, raw, "refresh")
    user = tok.user
    if user.status != "active":
        db.commit()
        raise AuthError("account_disabled", "Ce compte est désactivé.", 403)
    tokens = start_session(db, user)
    db.commit()
    return user, tokens


def logout(db: Session, raw: str) -> None:
    tok = db.scalar(select(AuthToken).where(AuthToken.token_hash == security.hash_token(raw), AuthToken.kind == "refresh"))
    if tok and tok.used_at is None:
        tok.used_at = security.utcnow()
        db.commit()


# ---------- réinitialisation ----------

def create_reset_link(db: Session, user: User) -> str:
    s = get_settings()
    _invalidate_tokens(db, user.id, "reset")
    raw = _issue_token(db, user, "reset", timedelta(minutes=s.reset_token_minutes))
    return _client_link("reset", raw)


def find_active_user(db: Session, email: str) -> User | None:
    user = db.scalar(select(User).where(User.email == normalize_email(email)))
    return user if user and user.status == "active" else None


def confirm_reset(db: Session, raw: str) -> tuple[User, str, SessionTokens]:
    tok = _consume_token(db, raw, "reset")
    user = tok.user
    if user.status != "active":
        db.commit()
        raise AuthError("account_disabled", "Ce compte est désactivé.", 403)
    pwd = _set_new_password(db, user)
    revoke_sessions(db, user.id)
    tokens = start_session(db, user)
    db.commit()
    return user, pwd, tokens


# ---------- administration ----------

def audit(db: Session, admin: User, action: str, target: User | None = None, detail: str = "") -> None:
    db.add(AdminAudit(admin_id=admin.id, action=action, target_user_id=target.id if target else None, detail=detail))


def set_disabled(db: Session, user: User, disabled: bool) -> None:
    if disabled:
        user.status = "disabled"
        revoke_sessions(db, user.id)
    else:
        user.status = "active" if user.password else "invited"


def delete_user(db: Session, user: User) -> None:
    db.execute(delete(LoginAttempt).where(LoginAttempt.email == user.email))
    db.delete(user)


def ensure_admin(db: Session) -> str | None:
    """Crée le compte admin au premier démarrage. Renvoie un lien d'invitation s'il faut l'activer."""
    email = normalize_email(get_settings().admin_email)
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = create_user(db, email, role="admin")
    elif user.role != "admin":
        user.role = "admin"
    link = create_invite_link(db, user) if user.status == "invited" else None
    db.commit()
    return link
