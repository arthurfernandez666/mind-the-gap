"""Routes des séances, des fiches de révision et de l'accueil."""

import os
import tempfile
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.data.db import get_db
from app.data.models import Card, User
from app.learner import cards
from app.tutor import claude, service

router = APIRouter(tags=["sessions"])
MAX_UPLOAD = 25 * 1024 * 1024


class SessionIn(BaseModel):
    kind: Literal["tell"] = "tell"
    theme: str | None = None


class TextTurnIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=4)
    duration_ms: int | None = Field(default=None, ge=0, le=3_600_000)


def tutor_down(exc: claude.TutorUnavailable) -> HTTPException:
    return HTTPException(503, detail={"code": "tutor_unavailable", "message": "Le correcteur ne répond pas pour le moment."})


@router.get("/today")
def today(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"cards_due": cards.due_count(db, user), "budget": claude.budget_state(db, user)}


@router.post("/sessions")
def create_session(body: SessionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = service.create_session(db, user, body.kind, body.theme)
    db.commit()
    return service.session_view(s)


@router.get("/sessions/{session_id}")
def get_session(session_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return service.session_view(service.get_session(db, user, session_id))


@router.post("/sessions/{session_id}/turns/audio")
def voice_turn(
    session_id: str,
    audio: UploadFile = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    s = service.get_session(db, user, session_id)
    # L'audio passe par un fichier temporaire, supprimé juste après la transcription.
    fd, path = tempfile.mkstemp(prefix="mtg-", suffix=os.path.splitext(audio.filename or "")[1] or ".audio")
    try:
        size = 0
        with os.fdopen(fd, "wb") as out:
            while chunk := audio.file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise HTTPException(413, detail={"code": "audio_too_long", "message": "Enregistrement trop lourd."})
                out.write(chunk)
        try:
            turn = service.add_voice_turn(db, user, s, path)
        except HTTPException:
            raise
        except Exception as exc:  # fichier illisible
            raise HTTPException(422, detail={"code": "bad_audio", "message": "Audio illisible."}) from exc
    finally:
        if os.path.exists(path):
            os.remove(path)
    db.commit()
    return service.turn_view(turn)


@router.post("/sessions/{session_id}/turns/text")
def text_turn(session_id: str, body: TextTurnIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = service.get_session(db, user, session_id)
    turn = service.add_text_turn(db, user, s, body.text)
    db.commit()
    return service.turn_view(turn)


@router.post("/turns/{turn_id}/spots")
def turn_spots(turn_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    turn = service.get_turn(db, user, turn_id)
    try:
        result = service.spots(db, user, turn)
    except claude.TutorUnavailable as exc:
        raise tutor_down(exc) from exc
    db.commit()
    return result


@router.post("/turns/{turn_id}/analysis")
def turn_analysis(turn_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    turn = service.get_turn(db, user, turn_id)
    try:
        result = service.full(db, user, turn)
    except claude.TutorUnavailable as exc:
        db.commit()  # garde la consommation enregistrée
        raise tutor_down(exc) from exc
    db.commit()
    return result


@router.post("/observations/{observation_id}/contest", status_code=204)
def contest(observation_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    service.contest(db, user, observation_id)
    db.commit()


@router.post("/sessions/{session_id}/end")
def end_session(session_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = service.get_session(db, user, session_id)
    summary = service.end_session(db, user, s)
    db.commit()
    return summary


@router.get("/reviews/due")
def due(user: User = Depends(current_user), db: Session = Depends(get_db)):
    items = db.scalars(cards.due_query(user).limit(50)).all()
    return {"cards": [cards.view(c) for c in items], "total": cards.due_count(db, user)}


@router.post("/reviews/{card_id}")
def review(card_id: str, body: ReviewIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    card = db.get(Card, card_id)
    if card is None or card.user_id != user.id:
        raise service.not_found("Fiche")
    cards.review(db, user, card, body.rating, body.duration_ms)
    db.commit()
    return cards.view(card)


@router.delete("/cards/{card_id}", status_code=204)
def delete_card(card_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    card = db.get(Card, card_id)
    if card is None or card.user_id != user.id:
        raise service.not_found("Fiche")
    db.delete(card)
    db.commit()
