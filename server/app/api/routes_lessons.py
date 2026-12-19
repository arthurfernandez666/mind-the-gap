"""Routes des cours sur mesure (onglet Cours)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.api.routes_sessions import tutor_down
from app.auth import service as auth_service
from app.data.db import get_db
from app.data.models import User
from app.tutor import claude, lessons, service

router = APIRouter(tags=["lessons"])


@router.get("/lessons")
def list_lessons(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return lessons.overview(db, user)


@router.post("/lessons/propose")
def propose(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Analyse les erreurs relevées et propose des cours, du plus prioritaire au moins prioritaire."""
    try:
        result = lessons.propose(db, user)
    except claude.TutorUnavailable as exc:
        db.commit()
        raise tutor_down(exc) from exc
    db.commit()
    return result


@router.get("/lessons/{lesson_id}")
def get_lesson(lesson_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    lesson = lessons.get(db, user, lesson_id)
    lang = auth_service.ensure_settings(db, user).explanation_lang or "en"
    return lessons.view(db, user, lesson, lang, full=True)


@router.post("/lessons/{lesson_id}/generate")
def generate(lesson_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Rédige le cours (une fois ; ensuite il est relu tel quel)."""
    lesson = lessons.get(db, user, lesson_id)
    try:
        result = lessons.generate(db, user, lesson)
    except claude.TutorUnavailable as exc:
        db.commit()
        raise tutor_down(exc) from exc
    db.commit()
    return result


@router.post("/lessons/{lesson_id}/practice")
def practice(lesson_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Crée une séance d'exercices à partir du cours."""
    lesson = lessons.get(db, user, lesson_id)
    s = lessons.practice(db, user, lesson)
    db.commit()
    return service.session_view(s)
