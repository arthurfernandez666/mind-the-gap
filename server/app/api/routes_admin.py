"""Routes d'administration : comptes, invitations, réinitialisations."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import admin_user
from app.api.schemas import CreateUserIn, user_view
from app.auth import service
from app.config import get_settings
from app.data.db import get_db
from app.data.models import User
from app.tutor import claude
from app.ops.mailer import invitation_mail, reset_mail, send_mail

router = APIRouter(prefix="/admin", tags=["admin"])


def _get_user(db: Session, user_id: str) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, detail={"code": "not_found", "message": "Compte introuvable."})
    return user


def _send_invite(background: BackgroundTasks, user: User, link: str) -> None:
    subject, text = invitation_mail(user.first_name, link, get_settings().invite_token_hours)
    background.add_task(send_mail, user.email, subject, text)


@router.get("/users")
def list_users(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    users = db.scalars(select(User).order_by(User.created_at)).all()
    # Coût Claude du mois par personne : montants seulement, jamais le contenu.
    return [user_view(u) | {"month_cost_usd": claude.budget_state(db, u)} for u in users]


@router.post("/users", status_code=201)
def create_user(
    body: CreateUserIn, background: BackgroundTasks, admin: User = Depends(admin_user), db: Session = Depends(get_db)
):
    user = service.create_user(db, body.email, body.first_name, body.native_language)
    link = service.create_invite_link(db, user)
    service.audit(db, admin, "create_user", user)
    db.commit()
    _send_invite(background, user, link)
    return {"user": user_view(user), "invite_link": link}


@router.post("/users/{user_id}/invite")
def reinvite(user_id: str, background: BackgroundTasks, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    user = _get_user(db, user_id)
    link = service.create_invite_link(db, user)
    service.audit(db, admin, "reinvite", user)
    db.commit()
    _send_invite(background, user, link)
    return {"invite_link": link}


@router.post("/users/{user_id}/reset")
def reset(user_id: str, background: BackgroundTasks, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    user = _get_user(db, user_id)
    if user.status != "active":
        raise HTTPException(409, detail={"code": "not_active", "message": "Seul un compte actif peut être réinitialisé."})
    link = service.create_reset_link(db, user)
    service.audit(db, admin, "reset", user)
    db.commit()
    subject, text = reset_mail(link, get_settings().reset_token_minutes)
    background.add_task(send_mail, user.email, subject, text)
    return {"reset_link": link}


@router.post("/users/{user_id}/disable")
def disable(user_id: str, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    user = _get_user(db, user_id)
    if user.id == admin.id:
        raise HTTPException(409, detail={"code": "self", "message": "Impossible de désactiver ton propre compte."})
    service.set_disabled(db, user, True)
    service.audit(db, admin, "disable", user)
    db.commit()
    return user_view(user)


@router.post("/users/{user_id}/enable")
def enable(user_id: str, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    user = _get_user(db, user_id)
    service.set_disabled(db, user, False)
    service.audit(db, admin, "enable", user)
    db.commit()
    return user_view(user)


@router.delete("/users/{user_id}", status_code=204)
def delete(user_id: str, admin: User = Depends(admin_user), db: Session = Depends(get_db)):
    user = _get_user(db, user_id)
    if user.id == admin.id:
        raise HTTPException(409, detail={"code": "self", "message": "Impossible de supprimer ton propre compte."})
    service.audit(db, admin, "delete", None, detail=user.id)
    service.delete_user(db, user)
    db.commit()
