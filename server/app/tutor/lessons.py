"""Cours sur mesure : à partir des erreurs réellement faites, proposer puis rédiger des cours ciblés.

1. propose() : Opus lit les erreurs récentes, les regroupe par cause (pas phrase par phrase) et propose
   plusieurs cours, du plus prioritaire au moins prioritaire.
2. generate() : quand l'apprenant ouvre un cours, Opus le rédige (règle, pourquoi on se trompe quand on
   parle sa langue maternelle, ses propres erreurs corrigées, astuces, exercices).
3. practice() : les exercices du cours se font dans une séance « Grammaire ciblée » ; à la fin, le cours
   est marqué fait avec son score.
"""

import random
from datetime import datetime, timezone
from functools import lru_cache
from typing import Literal

from fastapi import HTTPException
from pydantic import create_model
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.auth import service as auth_service
from app.config import get_settings
from app.data.models import Lesson, Observation, StudySession, User
from app.learner import taxonomy
from app.tutor import analysis, claude
from app.tutor.practice import _ctx

MIN_ERRORS = 3
DIGEST_LIMIT = 150
LESSON_FAMILIES = ("g.", "l.", "d.")  # grammaire, vocabulaire, discours : la prononciation a ses propres séances


def _skills():
    return Literal[tuple(k for k in taxonomy.skill_ids() if k.startswith(LESSON_FAMILIES))]  # type: ignore[valid-type]


@lru_cache
def schemas() -> dict:
    Pair = create_model("LessonPair", original=(str, ...), corrected=(str, ...))
    Proposal = create_model(
        "LessonProposal",
        title=(str, ...),
        skill_ids=(list[_skills()], ...),
        pattern=(str, ...),
        why=(str, ...),
        examples=(list[Pair], ...),
        errors=(int, ...),
    )
    Example = create_model("LessonExample", en=(str, ...), note=(str, ...))
    Section = create_model("LessonSection", heading=(str, ...), text=(str, ...), examples=(list[Example], ...))
    Mistake = create_model("LessonMistake", original=(str, ...), corrected=(str, ...), why=(str, ...))
    Exercise = create_model(
        "LessonExercise",
        type=(Literal["transform", "correct", "complete", "translate"], ...),
        prompt=(str, ...),
        answers=(list[str], ...),
        explanation=(str, ...),
    )
    return {
        "proposals": create_model("LessonProposals", lessons=(list[Proposal], ...)),
        "lesson": create_model(
            "LessonContent",
            summary=(str, ...),
            why_it_happens=(str, ...),
            sections=(list[Section], ...),
            your_mistakes=(list[Mistake], ...),
            tips=(list[str], ...),
            exercises=(list[Exercise], ...),
        ),
    }


def _errors(db: Session, user: User, skill_ids: list[str] | None = None, limit: int = DIGEST_LIMIT) -> list[Observation]:
    q = select(Observation).where(
        Observation.user_id == user.id,
        Observation.outcome == "error",
        Observation.contested.is_(False),
        func.length(Observation.original) > 2,  # pas les « ? » de « Je ne sais pas »
    )
    q = q.where(Observation.skill_id.in_(skill_ids)) if skill_ids else q.where(
        func.substr(Observation.skill_id, 1, 2).in_(LESSON_FAMILIES))
    return list(db.scalars(q.order_by(Observation.created_at.desc()).limit(limit)))


def _line(o: Observation) -> str:
    return f"- [{o.skill_id}] \"{o.original}\" -> \"{o.corrected}\" ({o.severity or 'unknown'}, {o.origin or 'unknown'}, {o.created_at:%Y-%m-%d})"


def get(db: Session, user: User, lesson_id: str) -> Lesson:
    lesson = db.get(Lesson, lesson_id)
    if lesson is None or lesson.user_id != user.id:
        raise HTTPException(404, detail={"code": "not_found", "message": "Cours introuvable."})
    return lesson


def _errors_since(db: Session, user: User, lesson: Lesson) -> int | None:
    since = lesson.practiced_at
    if since is None:
        return None
    return db.scalar(select(func.count(Observation.id)).where(
        Observation.user_id == user.id, Observation.outcome == "error", Observation.contested.is_(False),
        Observation.skill_id.in_(lesson.skill_ids), Observation.created_at > since)) or 0


def view(db: Session, user: User, lesson: Lesson, lang: str, full: bool = False) -> dict:
    out = {
        "id": lesson.id, "rank": lesson.rank, "status": lesson.status, "title": lesson.title,
        "skills": [{"id": k, "label": taxonomy.label(k, lang)} for k in lesson.skill_ids],
        "pattern": lesson.pattern, "why": lesson.why, "examples": lesson.examples, "errors": lesson.errors,
        "score": lesson.score, "errors_since": _errors_since(db, user, lesson),
        "exercises": len(lesson.content.get("exercises", [])) if lesson.content else 0,
    }
    if full:
        out["content"] = lesson.content
    return out


def overview(db: Session, user: User) -> dict:
    lang = auth_service.ensure_settings(db, user).explanation_lang or "en"
    lessons = db.scalars(select(Lesson).where(Lesson.user_id == user.id).order_by(Lesson.rank, Lesson.created_at)).all()
    errors = _errors(db, user)
    return {
        "lessons": [view(db, user, l, lang) for l in lessons],
        "errors": len(errors),
        "min_errors": MIN_ERRORS,
        "can_propose": len(errors) >= MIN_ERRORS,
    }


# ------------------------------------------------------------------ Propositions

def propose(db: Session, user: User) -> dict:
    errors = _errors(db, user)
    if len(errors) < MIN_ERRORS:
        raise HTTPException(400, detail={"code": "not_enough_data",
                                         "message": "Pas encore assez d'erreurs relevées pour proposer des cours."})
    lang, ctx = _ctx(db, user)
    written = db.scalars(select(Lesson).where(Lesson.user_id == user.id, Lesson.status != "proposed")).all()
    done = "\n".join(f"- {l.title} ({', '.join(l.skill_ids)}; status {l.status}"
                     + (f", practised on {l.practiced_at:%Y-%m-%d}" if l.practiced_at else "") + ")" for l in written)
    system, _ = analysis.prompt("lessons")
    model = claude.pick_model(db, user, get_settings().model_analysis)
    out = claude.structured(
        db, user, call="lesson_plan", model=model, system=system, fast=False, schema=schemas()["proposals"],
        prompt=(f"{ctx}\n\nThe learner's recent mistakes, newest first ({len(errors)}):\n"
                + "\n".join(_line(o) for o in errors)
                + f"\n\nLessons already written for this learner (propose one again only if the mistakes continue "
                  f"after it was practised):\n{done or 'none'}\n\nPropose lessons."),
    )
    # Les anciennes propositions non ouvertes sont remplacées ; les cours rédigés restent.
    db.execute(delete(Lesson).where(Lesson.user_id == user.id, Lesson.status == "proposed"))
    rank = 0
    for p in out.lessons[:6]:
        if not p.skill_ids:
            continue
        rank += 1
        db.add(Lesson(user_id=user.id, rank=rank, status="proposed", title=p.title[:200], skill_ids=list(dict.fromkeys(p.skill_ids)),
                      pattern=p.pattern, why=p.why, examples=[e.model_dump() for e in p.examples[:4]], errors=max(0, p.errors)))
    for i, kept in enumerate(sorted(written, key=lambda l: l.rank), start=1):
        kept.rank = rank + i
    db.flush()
    return overview(db, user)


# ------------------------------------------------------------------ Rédaction

def generate(db: Session, user: User, lesson: Lesson) -> dict:
    lang = auth_service.ensure_settings(db, user).explanation_lang or "en"
    if lesson.content:
        return view(db, user, lesson, lang, full=True)
    _lang, ctx = _ctx(db, user)
    related = _errors(db, user, lesson.skill_ids, limit=12)
    system, version = analysis.prompt("lessons")
    model = claude.pick_model(db, user, get_settings().model_analysis)
    examples = "\n".join(f"- \"{e['original']}\" -> \"{e['corrected']}\"" for e in lesson.examples)
    out = claude.structured(
        db, user, call="lesson", model=model, system=system, fast=False, schema=schemas()["lesson"],
        prompt=(f"{ctx}\n\nLesson to write: {lesson.title}\nSkills: "
                + ", ".join(f"{k} ({taxonomy.label(k, 'en')})" for k in lesson.skill_ids)
                + f"\nWhat the learner does: {lesson.pattern}\nTypical mistakes:\n{examples}\n"
                + "Other related mistakes, newest first:\n" + ("\n".join(_line(o) for o in related) or "none")
                + "\n\nWrite the lesson."),
    )
    lesson.content = out.model_dump() | {"prompt_version": version}
    lesson.status = "ready"
    lesson.generated_at = datetime.now(timezone.utc)
    return view(db, user, lesson, lang, full=True)


# ------------------------------------------------------------------ Entraînement

def practice(db: Session, user: User, lesson: Lesson) -> StudySession:
    if not lesson.content:
        raise HTTPException(400, detail={"code": "lesson_not_ready", "message": "Cours pas encore rédigé."})
    c = lesson.content
    example = next((e["en"] for s in c.get("sections", []) for e in s.get("examples", [])), "")
    themes = auth_service.ensure_settings(db, user).themes or ["daily"]
    topic = {"title": lesson.title, "rule": c.get("summary", ""), "example": example,
             "items": [dict(e) for e in c.get("exercises", [])][:10], "skill_id": lesson.skill_ids[0], "lesson_id": lesson.id,
             "prompt_version": c.get("prompt_version", "")}
    s = StudySession(user_id=user.id, kind="grammar", theme=random.choice(themes), topic_id=f"lesson:{lesson.id}"[:40], topic=topic)
    db.add(s)
    db.flush()
    return s


def finish_practice(db: Session, user: User, s: StudySession, correct: int, errors: int) -> None:
    lesson = db.get(Lesson, s.topic.get("lesson_id"))
    if lesson is None or lesson.user_id != user.id:
        return
    total = correct + errors
    lesson.score = round(correct / total, 2) if total else None
    lesson.practiced_at = datetime.now(timezone.utc)
    lesson.status = "done"
