"""Routes des séances, des fiches de révision et de l'accueil."""

import os
import tempfile
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.data.db import get_db
from app.data.models import Card, User
from app.learner import cards
from app.speech import transcribe as speech
from app.tutor import chat, claude, practice, service

router = APIRouter(tags=["sessions"])
MAX_UPLOAD = 25 * 1024 * 1024


class SessionIn(BaseModel):
    kind: Literal["tell", "vocabulary", "grammar", "pronunciation", "fluency", "listen", "roleplay", "chat"] = "tell"
    theme: str | None = None


class TextTurnIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


Step = Literal["recall", "sentence", "item", "pair", "word", "question", "retell"]


class AnswerIn(BaseModel):
    step: Step
    index: int = Field(ge=0, le=50)
    text: str = Field(max_length=5000)
    duration_ms: int | None = Field(default=None, ge=0, le=600_000)
    played: str | None = Field(default=None, max_length=100)


class ReplyIn(BaseModel):
    turn_id: str


class WordsIn(BaseModel):
    words: list[str] = Field(min_length=1, max_length=15)


def _require(s, kind: str):
    if s.kind != kind:
        raise HTTPException(400, detail={"code": "bad_item", "message": "Pas pour ce type de séance."})


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=4)
    duration_ms: int | None = Field(default=None, ge=0, le=3_600_000)


def tutor_down(exc: claude.TutorUnavailable) -> HTTPException:
    return HTTPException(503, detail={"code": "tutor_unavailable", "message": "Le correcteur ne répond pas pour le moment."})


@router.get("/today")
def today(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"cards_due": cards.due_count(db, user), "budget": claude.budget_state(db, user)}


def save_upload(audio: UploadFile) -> str:
    """Copie l'audio dans un fichier temporaire (à supprimer par l'appelant)."""
    fd, path = tempfile.mkstemp(prefix="mtg-", suffix=os.path.splitext(audio.filename or "")[1] or ".audio")
    size = 0
    with os.fdopen(fd, "wb") as out:
        while chunk := audio.file.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_UPLOAD:
                out.close()
                os.remove(path)
                raise HTTPException(413, detail={"code": "audio_too_long", "message": "Enregistrement trop lourd."})
            out.write(chunk)
    return path


@router.post("/sessions")
def create_session(body: SessionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    try:
        s = service.create_session(db, user, body.kind, body.theme)
    except claude.TutorUnavailable as exc:
        db.commit()  # garde la consommation enregistrée
        raise tutor_down(exc) from exc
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
    path = save_upload(audio)
    try:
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


def _answer(db, user, s, body: AnswerIn, mode: str, words: list) -> dict:
    try:
        result = service.answer(db, user, s, step=body.step, index=body.index, text=body.text, words=words, mode=mode,
                                duration_ms=body.duration_ms, played=body.played)
    except claude.TutorUnavailable as exc:
        db.commit()
        raise tutor_down(exc) from exc
    db.commit()
    return result


@router.post("/sessions/{session_id}/answers")
def answer_text(session_id: str, body: AnswerIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Réponse à un exercice, écrite (ou choix d'une paire minimale)."""
    s = service.get_session(db, user, session_id)
    return _answer(db, user, s, body, "text", [])


@router.post("/sessions/{session_id}/answers/audio")
def answer_voice(
    session_id: str,
    step: Step = Form(...),
    index: int = Form(..., ge=0, le=50),
    duration_ms: int | None = Form(default=None),
    audio: UploadFile = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    """Réponse orale à un exercice : transcrite ici, puis vérifiée comme une réponse écrite."""
    s = service.get_session(db, user, session_id)
    path = save_upload(audio)
    try:
        try:
            result = speech.transcribe(path)
        except Exception as exc:
            raise HTTPException(422, detail={"code": "bad_audio", "message": "Audio illisible."}) from exc
    finally:
        if os.path.exists(path):
            os.remove(path)
    if result["metrics"]["duration_s"] > (180 if step == "retell" else 60):
        raise HTTPException(413, detail={"code": "audio_too_long", "message": "Réponse trop longue."})
    if not result["words"]:
        raise HTTPException(422, detail={"code": "no_speech", "message": "Aucune parole détectée."})
    body = AnswerIn(step=step, index=index, text=result["text"][:5000], duration_ms=duration_ms)
    return _answer(db, user, s, body, "voice", result["words"])


@router.post("/sessions/{session_id}/reply")
def roleplay_reply(session_id: str, body: ReplyIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Conversation (jeu de rôle ou libre) : réponse de l'IA après le tour de l'apprenant."""
    s = service.get_session(db, user, session_id)
    if s.kind not in ("roleplay", "chat"):
        _require(s, "roleplay")
    turn = service.get_turn(db, user, body.turn_id)
    if turn.session_id != s.id:
        raise service.not_found("Réplique")
    try:
        result = chat.chat_reply(db, user, s, turn) if s.kind == "chat" else practice.roleplay_reply(db, user, s, turn)
    except claude.TutorUnavailable as exc:
        db.commit()
        raise tutor_down(exc) from exc
    db.commit()
    return result


@router.post("/sessions/{session_id}/retry")
def chat_retry(session_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Conversation libre : refaire le dernier échange."""
    s = service.get_session(db, user, session_id)
    _require(s, "chat")
    result = chat.chat_retry(db, user, s)
    db.commit()
    return result


@router.post("/sessions/{session_id}/debrief")
def chat_debrief(session_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Conversation libre : reprise détaillée de chaque message et types d'erreurs récurrents."""
    s = service.get_session(db, user, session_id)
    _require(s, "chat")
    try:
        result = chat.debrief(db, user, s)
    except claude.TutorUnavailable as exc:
        db.commit()
        raise tutor_down(exc) from exc
    db.commit()
    return result


@router.post("/sessions/{session_id}/help")
def roleplay_help(session_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = service.get_session(db, user, session_id)
    _require(s, "roleplay")
    try:
        result = practice.roleplay_help(db, user, s)
    except claude.TutorUnavailable as exc:
        db.commit()
        raise tutor_down(exc) from exc
    db.commit()
    return result


@router.post("/sessions/{session_id}/feedback")
def roleplay_feedback(session_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Conversation : analyse détaillée de toutes les répliques de l'apprenant."""
    s = service.get_session(db, user, session_id)
    _require(s, "roleplay")
    turn = practice.combined_turn(db, user, s)
    try:
        result = service.full(db, user, turn)
    except claude.TutorUnavailable as exc:
        db.commit()
        raise tutor_down(exc) from exc
    db.commit()
    return {**result, "goal": s.topic["goal"], "goal_reached": bool(s.topic.get("goal_reached")), "turn_id": turn.id}


@router.post("/sessions/{session_id}/words")
def listen_words(session_id: str, body: WordsIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Écouter et reformuler : mots inconnus touchés dans le texte -> fiches."""
    s = service.get_session(db, user, session_id)
    _require(s, "listen")
    words = [w.strip()[:60] for w in body.words if w.strip()]
    try:
        made = practice.word_cards(db, user, s, words)
    except claude.TutorUnavailable as exc:
        db.commit()
        raise tutor_down(exc) from exc
    db.commit()
    return {"cards_created": made}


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
