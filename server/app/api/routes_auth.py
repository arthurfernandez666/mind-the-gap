"""Routes d'authentification."""

from fastapi import APIRouter, BackgroundTasks, Depends, Header
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.api.schemas import ChallengeIn, EmailIn, LoginIn, PasskeyVerifyIn, RefreshIn, TokenIn, session_view
from app.auth import passkeys, service
from app.config import get_settings
from app.data.db import get_db
from app.data.models import User
from app.ops.mailer import reset_mail, send_mail

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/invite/accept")
def accept_invite(body: TokenIn, db: Session = Depends(get_db)):
    user, password, tokens = service.accept_invite(db, body.token)
    return session_view(user, tokens, password)


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user, tokens = service.login(db, body.email, body.password)
    return session_view(user, tokens)


@router.post("/refresh")
def refresh(body: RefreshIn, db: Session = Depends(get_db)):
    user, tokens = service.refresh_session(db, body.refresh_token)
    return session_view(user, tokens)


@router.post("/logout", status_code=204)
def logout(body: RefreshIn, db: Session = Depends(get_db)):
    service.logout(db, body.refresh_token)


@router.post("/reset/request", status_code=202)
def reset_request(body: EmailIn, background: BackgroundTasks, db: Session = Depends(get_db)):
    # Même réponse que le compte existe ou non
    user = service.find_active_user(db, body.email)
    if user is not None:
        link = service.create_reset_link(db, user)
        db.commit()
        subject, text = reset_mail(link, get_settings().reset_token_minutes)
        background.add_task(send_mail, user.email, subject, text)
    return {"status": "sent_if_exists"}


@router.post("/reset/confirm")
def reset_confirm(body: TokenIn, db: Session = Depends(get_db)):
    user, password, tokens = service.confirm_reset(db, body.token)
    return session_view(user, tokens, password)


@router.post("/passkey/register/options")
def passkey_register_options(
    user: User = Depends(current_user), db: Session = Depends(get_db), origin: str | None = Header(default=None)
):
    return passkeys.registration_options(db, user, origin)


@router.post("/passkey/register/verify")
def passkey_register_verify(
    body: PasskeyVerifyIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    origin: str | None = Header(default=None),
):
    pk = passkeys.verify_registration(db, user, body.challenge_id, body.credential, body.name, origin)
    return passkeys.public_view(pk)


@router.post("/passkey/login/options")
def passkey_login_options(db: Session = Depends(get_db), origin: str | None = Header(default=None)):
    return passkeys.authentication_options(db, origin)


@router.post("/passkey/login/verify")
def passkey_login_verify(body: ChallengeIn, db: Session = Depends(get_db), origin: str | None = Header(default=None)):
    user, tokens = passkeys.verify_authentication(db, body.challenge_id, body.credential, origin)
    return session_view(user, tokens)
