"""Fiches de révision planifiées par FSRS (répétition espacée, algorithme libre d'Anki)."""

from datetime import datetime, timezone
from functools import lru_cache

from fsrs import Card as FsrsCard
from fsrs import Rating, Scheduler
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.security import aware
from app.data.models import Card, Review, User

RATINGS = {1: Rating.Again, 2: Rating.Hard, 3: Rating.Good, 4: Rating.Easy}


@lru_cache
def scheduler() -> Scheduler:
    # Réglages standards ; l'ajustement sur l'historique de chacun viendra avec assez de révisions.
    return Scheduler(desired_retention=0.9, enable_fuzzing=True)


def create(db: Session, user: User, *, skill_id: str, kind: str, front: str, back: str, note: str = "", observation_id=None):
    """Nouvelle fiche, à réviser tout de suite. Ignore un doublon exact déjà présent."""
    front, back = front.strip(), back.strip()
    if not front or not back:
        return None
    exists = db.scalar(select(Card.id).where(Card.user_id == user.id, Card.front == front, Card.back == back))
    if exists:
        return None
    state = FsrsCard()
    card = Card(
        user_id=user.id,
        skill_id=skill_id,
        kind=kind,
        front=front,
        back=back,
        note=note,
        observation_id=observation_id,
        fsrs=state.to_dict(),
        due=state.due,
    )
    db.add(card)
    return card


def due_query(user: User, now: datetime | None = None):
    now = now or datetime.now(timezone.utc)
    return select(Card).where(Card.user_id == user.id, Card.due <= now).order_by(Card.due)


def due_count(db: Session, user: User) -> int:
    return db.scalar(select(func.count()).select_from(due_query(user).subquery())) or 0


def review(db: Session, user: User, card: Card, rating: int, duration_ms: int | None = None) -> Card:
    state = FsrsCard.from_dict(card.fsrs)
    state, _log = scheduler().review_card(state, RATINGS[rating], datetime.now(timezone.utc))
    card.fsrs = state.to_dict()
    card.due = state.due
    card.reps += 1
    if rating == 1:
        card.lapses += 1
    db.add(Review(card_id=card.id, user_id=user.id, rating=rating, duration_ms=duration_ms))
    return card


def view(card: Card) -> dict:
    return {
        "id": card.id,
        "skill_id": card.skill_id,
        "kind": card.kind,
        "front": card.front,
        "back": card.back,
        "note": card.note,
        "due": aware(card.due).isoformat(),
        "reps": card.reps,
    }
