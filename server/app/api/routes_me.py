"""Routes du compte connecté : profil, réglages, passkeys, export, suppression."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.api.schemas import SettingsPatch, settings_view, user_view
from app.auth import passkeys, security, service
from app.data.db import get_db
from app.data.models import Card, Lesson, Observation, Passkey, Review, StudySession, Turn, User

router = APIRouter(prefix="/me", tags=["me"])


@router.get("")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    settings = service.ensure_settings(db, user)
    db.commit()
    return {"user": user_view(user), "settings": settings_view(settings)}


@router.patch("/settings")
def patch_settings(body: SettingsPatch, user: User = Depends(current_user), db: Session = Depends(get_db)):
    settings = service.ensure_settings(db, user)
    changes = body.model_dump(exclude_unset=True)
    for key, value in changes.items():
        if value is None and key != "stats_consent":
            continue
        setattr(settings, key, value)
    if "stats_consent" in changes:
        settings.stats_consent_at = security.utcnow()
    db.commit()
    return settings_view(settings)


@router.get("/passkeys")
def list_passkeys(user: User = Depends(current_user)):
    return [passkeys.public_view(p) for p in user.passkeys]


@router.delete("/passkeys/{passkey_id}", status_code=204)
def delete_passkey(passkey_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    pk = db.get(Passkey, passkey_id)
    if pk is None or pk.user_id != user.id:
        raise HTTPException(404, detail={"code": "not_found", "message": "Passkey introuvable."})
    db.delete(pk)
    db.commit()


@router.get("/export")
def export(user: User = Depends(current_user), db: Session = Depends(get_db)):
    settings = service.ensure_settings(db, user)
    from app.learner import cards as card_service
    from app.tutor import service as tutor

    mine = lambda model: db.scalars(select(model).where(model.user_id == user.id)).all()  # noqa: E731
    return {
        "user": user_view(user),
        "settings": settings_view(settings),
        "passkeys": [passkeys.public_view(p) for p in user.passkeys],
        "sessions": [tutor.session_view(s) for s in mine(StudySession)],
        "turns": [{"session_id": t.session_id} | tutor.turn_view(t) for t in mine(Turn)],
        "observations": [
            {k: getattr(o, k) for k in ("turn_id", "skill_id", "outcome", "original", "corrected", "explanation", "priority", "contested")}
            for o in mine(Observation)
        ],
        "cards": [card_service.view(c) for c in mine(Card)],
        "lessons": [{k: getattr(l, k) for k in ("title", "status", "skill_ids", "pattern", "examples", "content", "score")}
                    for l in mine(Lesson)],
        "reviews": [{"card_id": r.card_id, "rating": r.rating, "at": r.reviewed_at.isoformat()} for r in mine(Review)],
    }


@router.delete("", status_code=204)
def delete_me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role == "admin":
        raise HTTPException(
            409, detail={"code": "admin_cannot_delete", "message": "Le compte administrateur ne peut pas être supprimé."}
        )
    service.delete_user(db, user)
    db.commit()
