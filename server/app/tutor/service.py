"""Séances : création, tours (voix ou texte), repérage rapide, analyse complète, fin de séance.

Tout passe par l'utilisateur connecté : une séance ou un tour d'un autre compte est introuvable.
"""

import logging
import random

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import service as auth_service
from app.auth.security import aware, utcnow
from app.config import get_settings
from app.data.models import Analysis, Card, Observation, StudySession, Turn, User
from app.learner import cards, taxonomy
from app.speech import transcribe as speech
from app.tutor import analysis, claude, topics

log = logging.getLogger("mind_the_gap")
KINDS = {"tell"}


def not_found(what: str = "Séance") -> HTTPException:
    return HTTPException(404, detail={"code": "not_found", "message": f"{what} introuvable."})


def get_session(db: Session, user: User, session_id: str) -> StudySession:
    s = db.get(StudySession, session_id)
    if s is None or s.user_id != user.id:
        raise not_found()
    return s


def get_turn(db: Session, user: User, turn_id: str) -> Turn:
    t = db.get(Turn, turn_id)
    if t is None or t.user_id != user.id:
        raise not_found("Prise de parole")
    return t


# ------------------------------------------------------------------ Séance

def create_session(db: Session, user: User, kind: str, theme: str | None) -> StudySession:
    if kind not in KINDS:
        raise HTTPException(400, detail={"code": "unsupported_kind", "message": "Type de séance pas encore disponible."})
    settings = auth_service.ensure_settings(db, user)
    theme = theme if theme in topics.bank() else random.choice(settings.themes or ["daily"])
    recent = set(
        db.scalars(
            select(StudySession.topic_id)
            .where(StudySession.user_id == user.id)
            .order_by(StudySession.started_at.desc())
            .limit(12)
        )
    )
    topic = topics.pick(theme, recent)
    s = StudySession(user_id=user.id, kind=kind, theme=theme, topic_id=topic["id"], topic=topic)
    db.add(s)
    db.flush()
    return s


def session_view(s: StudySession) -> dict:
    return {
        "id": s.id,
        "kind": s.kind,
        "theme": s.theme,
        "topic": s.topic,
        "status": s.status,
        "started_at": aware(s.started_at).isoformat(),
        "metrics": s.metrics,
    }


def _next_rank(db: Session, s: StudySession) -> int:
    return len(db.scalars(select(Turn.id).where(Turn.session_id == s.id)).all()) + 1


def add_voice_turn(db: Session, user: User, s: StudySession, audio_path: str) -> Turn:
    result = speech.transcribe(audio_path)
    if result["metrics"]["duration_s"] > get_settings().max_audio_seconds + 5:
        raise HTTPException(413, detail={"code": "audio_too_long", "message": "Enregistrement trop long."})
    if not result["words"]:
        raise HTTPException(422, detail={"code": "no_speech", "message": "Aucune parole détectée."})
    turn = Turn(
        session_id=s.id, user_id=user.id, rank=_next_rank(db, s), mode="voice",
        text=result["text"], words=result["words"], metrics=result["metrics"],
    )
    db.add(turn)
    db.flush()
    return turn


def add_text_turn(db: Session, user: User, s: StudySession, text: str) -> Turn:
    words = text.split()
    turn = Turn(
        session_id=s.id, user_id=user.id, rank=_next_rank(db, s), mode="text",
        text=text.strip(), words=[], metrics={"words": len(words)},
    )
    db.add(turn)
    db.flush()
    return turn


def turn_view(t: Turn) -> dict:
    return {
        "id": t.id,
        "rank": t.rank,
        "mode": t.mode,
        "text": t.text,
        "metrics": t.metrics,
        "unclear_words": speech.low_confidence(t.words) if t.mode == "voice" else [],
    }


# ------------------------------------------------------------------ Analyses

def _contexts(db: Session, user: User, s: StudySession, turn: Turn) -> tuple[str, str]:
    settings = auth_service.ensure_settings(db, user)
    lang = settings.explanation_lang or "en"
    ctx = analysis.learner_context(user.native_language, lang, settings.accent, settings.formality)
    return lang, f"{ctx}\n{analysis.task_context(s.topic, turn.mode)}"


def _existing(db: Session, turn: Turn, kind: str) -> Analysis | None:
    return db.scalar(select(Analysis).where(Analysis.turn_id == turn.id, Analysis.kind == kind))


def spots(db: Session, user: User, turn: Turn) -> dict:
    """Repérage rapide (Haiku) : passages à corriger soi-même, sans la correction."""
    done = _existing(db, turn, "spots")
    if done:
        return done.result
    s = db.get(StudySession, turn.session_id)
    _, ctx = _contexts(db, user, s, turn)
    system, version = analysis.prompt("spots")
    model = get_settings().model_fast
    out = claude.structured(
        db, user, call="spots", model=model, system=system, fast=True, schema=analysis.Spots,
        prompt=f"{ctx}\n\nTranscript:\n{turn.text}",
    )
    items = []
    for spot in out.spots[:5]:
        span = analysis.find_span(turn.text, spot.quote)
        if span:
            items.append({"span": span, "quote": turn.text[span[0]:span[1]], "hint": spot.hint})
    result = {"spots": items}
    db.add(Analysis(turn_id=turn.id, user_id=user.id, kind="spots", model=model, prompt_version=version,
                    taxonomy_version=taxonomy.version(), result=result))
    return result


def full(db: Session, user: User, turn: Turn) -> dict:
    """Analyse complète (Opus, ou Haiku en mode économique) : corrections, fiches, observations."""
    done = _existing(db, turn, "full")
    if done:
        return done.result
    s = db.get(StudySession, turn.session_id)
    lang, ctx = _contexts(db, user, s, turn)
    budget = claude.budget_state(db, user)
    model = claude.pick_model(db, user, get_settings().model_analysis)
    system, version = analysis.prompt("analyze")
    unclear = speech.low_confidence(turn.words) if turn.mode == "voice" else []
    out = claude.structured(
        db, user, call="analysis", model=model, system=system, fast=False, schema=analysis.full_schema(),
        prompt=(
            f"{ctx}\n\nTranscript:\n{turn.text}\n\n"
            f"Pronunciation candidates (low recogniser confidence): {', '.join(unclear) or 'none'}"
        ),
    )
    allowed = set(taxonomy.skill_ids(written=turn.mode == "text"))
    corrections, details, positives_obs = [], [], []
    for o in out.observations:
        if o.skill_id not in allowed:
            continue
        obs = Observation(
            user_id=user.id, turn_id=turn.id, skill_id=o.skill_id, outcome=o.outcome, operation=o.operation,
            severity=o.severity, origin=o.origin, original=o.original, corrected=o.corrected,
            explanation=o.explanation, priority=o.priority and o.outcome == "error",
        )
        db.add(obs)
        db.flush()
        if o.outcome == "correct":
            positives_obs.append(obs.id)
            continue
        item = {
            "id": obs.id,
            "skill_id": o.skill_id,
            "skill": taxonomy.label(o.skill_id, lang),
            "severity": o.severity,
            "original": o.original,
            "corrected": o.corrected,
            "explanation": o.explanation,
            "span": analysis.find_span(turn.text, o.original),
        }
        (corrections if obs.priority else details).append(item)
    created = 0
    for c in out.cards[:5]:
        if c.skill_id in allowed and cards.create(db, user, skill_id=c.skill_id, kind=c.kind, front=c.front, back=c.back):
            created += 1
    result = {
        "corrections": corrections[:5],
        "details": corrections[5:] + details,
        "natural_version": out.natural_version,
        "pronunciation": [
            {"word": p.word, "skill_id": p.skill_id, "skill": taxonomy.label(p.skill_id, lang), "tip": p.tip}
            for p in out.pronunciation
        ] if turn.mode == "voice" else [],
        "positives": out.positives[:3],
        "cards_created": created,
        "cefr_estimate": out.cefr_estimate,
        "economy": model != get_settings().model_analysis,
        "budget_warning": budget["warning"],
    }
    db.add(Analysis(turn_id=turn.id, user_id=user.id, kind="full", model=model, prompt_version=version,
                    taxonomy_version=taxonomy.version(), result=result))
    return result


def contest(db: Session, user: User, observation_id: int) -> None:
    obs = db.get(Observation, observation_id)
    if obs is None or obs.user_id != user.id:
        raise not_found("Correction")
    obs.contested = True


# ------------------------------------------------------------------ Fin de séance

def end_session(db: Session, user: User, s: StudySession) -> dict:
    turns = db.scalars(select(Turn).where(Turn.session_id == s.id).order_by(Turn.rank)).all()
    turn_ids = [t.id for t in turns]
    errors = db.scalars(
        select(Observation).where(Observation.turn_id.in_(turn_ids), Observation.outcome == "error")
    ).all() if turn_ids else []
    new_cards = db.scalars(select(Card).where(Card.user_id == user.id, Card.created_at >= s.started_at)).all()
    voice = [t for t in turns if t.mode == "voice"]
    summary = {
        "minutes": round(((utcnow() - aware(s.started_at)).total_seconds()) / 60, 1),
        "turns": len(turns),
        "words": sum(t.metrics.get("words", 0) for t in turns),
        "wpm": voice[-1].metrics.get("wpm") if voice else None,
        "errors": len(errors),
        "cards_created": len(new_cards),
        "attempts": [
            {"rank": t.rank, "wpm": t.metrics.get("wpm"), "words": t.metrics.get("words"),
             "priority_errors": sum(1 for o in errors if o.turn_id == t.id and o.priority)}
            for t in turns
        ],
    }
    s.status = "done"
    s.ended_at = utcnow()
    s.metrics = summary
    return summary
