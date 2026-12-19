"""Séances de l'étape 4 : Fluidité 4/3/2, Écouter et reformuler, Conversation (jeu de rôle).

Contenu et répliques par Haiku (docs/SPEC.md § 9 quater) ; l'analyse détaillée reprend celle de
« Raconter » (Opus) sur la reformulation ou sur l'ensemble des répliques de l'apprenant.
"""

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import service as auth_service
from app.config import get_settings
from app.data.models import Analysis, StudySession, Turn, User
from app.learner import cards
from app.tutor import analysis, claude, exercises

ROUNDS = {"4/3/2": [240, 180, 120], "2/1.5/1": [120, 90, 60]}
MAX_EXCHANGES = 12


def _ctx(db: Session, user: User) -> tuple[str, str]:
    settings = auth_service.ensure_settings(db, user)
    lang = settings.explanation_lang or "en"
    ctx = analysis.learner_context(user.native_language, lang, settings.accent, settings.formality)
    return lang, f"{ctx}\nLevel: {exercises._level(db, user)}."


def _fast(db, user, call, system, prompt, schema):
    return claude.structured(db, user, call=call, model=get_settings().model_fast, system=system, prompt=prompt,
                             schema=schema, fast=True)


# ------------------------------------------------------------------ Fluidité 4/3/2

class Remarks(BaseModel):
    remarks: list[str] = Field(description="1 or 2 short remarks in the explanation language")


FLUENCY_SYSTEM = (
    "You coach fluency in a 4/3/2 activity (Nation): the learner told the same story three times with less time "
    "each round. You get the fluency measures per round. Write 1 or 2 short, encouraging, concrete remarks in the "
    "explanation language: what improved (speech rate, fewer long pauses, fewer fillers, longer runs) and one thing "
    "to try next time. Never comment on grammar. Speech rate excludes fillers; long pauses are silences of 1 s or more."
)


def fluency_rounds(db: Session, user: User) -> list[int]:
    minutes = auth_service.ensure_settings(db, user).session_minutes or 10
    return ROUNDS["2/1.5/1"] if minutes < 10 else ROUNDS["4/3/2"]


def fluency_remarks(db: Session, user: User, turns: list[Turn]) -> list[str]:
    _lang, ctx = _ctx(db, user)
    lines = [
        f"Round {i + 1}: {t.metrics.get('duration_s')} s, {t.metrics.get('wpm')} words/min, "
        f"{t.metrics.get('long_pauses')} long pauses, {t.metrics.get('fillers')} fillers"
        + (f", mean run between long pauses {t.metrics.get('mean_run')} words" if t.metrics.get("long_pauses") else "")
        for i, t in enumerate(turns)
    ]
    try:
        return _fast(db, user, "fluency_remarks", FLUENCY_SYSTEM, ctx + "\n" + "\n".join(lines), Remarks).remarks[:2]
    except claude.TutorUnavailable:
        return []


# ------------------------------------------------------------------ Écouter et reformuler

class Question(BaseModel):
    question: str
    answers: list[str]


class Passage(BaseModel):
    title: str
    text: str
    questions: list[Question]
    key_points: list[str]


class Coverage(BaseModel):
    covered: list[int] = Field(description="indexes (0-based) of the key points the summary contains")
    feedback: str = Field(description="one or two short sentences in the explanation language")


COVERAGE_SYSTEM = (
    "You check a learner's spoken summary of a passage they listened to. The summary comes from a speech "
    "recogniser: ignore punctuation, capital letters and fillers. A key point counts as covered if its meaning is "
    "there, even in simple or imperfect English. feedback: in the explanation language, say briefly what was well "
    "summarised and what was missing. Do not correct grammar here."
)


def listen_plan(db: Session, user: User, theme: str) -> dict:
    _lang, ctx = _ctx(db, user)
    system, version = analysis.prompt("listen")
    out = _fast(db, user, "gen_listen", system, f"{ctx}\nTheme: {theme}.", Passage)
    return {"title": out.title, "text": out.text, "questions": [q.model_dump() for q in out.questions[:3]],
            "key_points": out.key_points[:5], "prompt_version": version}


def coverage(db: Session, user: User, s: StudySession, summary: str) -> dict:
    _lang, ctx = _ctx(db, user)
    points = s.topic["key_points"]
    listing = "\n".join(f"{i}. {p}" for i, p in enumerate(points))
    out = _fast(db, user, "retell", COVERAGE_SYSTEM,
                f"{ctx}\nPassage:\n{s.topic['text']}\n\nKey points:\n{listing}\n\nLearner's summary:\n{summary}", Coverage)
    covered = sorted({i for i in out.covered if 0 <= i < len(points)})
    return {"key_points": points, "covered": covered, "feedback": out.feedback}


class WordCard(BaseModel):
    word: str = Field(description="the word, or the whole expression it belongs to in the passage (e.g. 'give someone a ring')")
    meaning: str = Field(description="a short equivalent in the explanation language, a few words, no full sentence")
    example: str = Field(description="the sentence of the passage where it appears")


class WordCards(BaseModel):
    cards: list[WordCard]


WORDS_SYSTEM = (
    "For each word the learner tapped in the passage, give the expression it belongs to (a phrasal verb, collocation "
    "or idiom when it is part of one, otherwise the word in its base form) and its meaning as used in the passage: a "
    "short equivalent of a few words in the explanation language, like the back of a flashcard, not a definition."
)


def word_cards(db: Session, user: User, s: StudySession, words: list[str]) -> int:
    """Mots inconnus touchés dans le texte -> fiches (sens dans la langue d'explication)."""
    _lang, ctx = _ctx(db, user)
    out = _fast(db, user, "words", WORDS_SYSTEM,
                f"{ctx}\nPassage:\n{s.topic['text']}\n\nWords: {'; '.join(words)}", WordCards)
    made = 0
    for c in out.cards[: len(words)]:
        if cards.create(db, user, skill_id="l.domain", kind="word", front=c.meaning, back=c.word, note=c.example):
            made += 1
    return made


# ------------------------------------------------------------------ Conversation

class Scenario(BaseModel):
    title: str
    situation: str
    learner_role: str
    ai_role: str
    goal: str
    opening: str


class Note(BaseModel):
    original: str = ""
    corrected: str = ""


class Reply(BaseModel):
    reply: str
    note: Note
    goal_reached: bool
    ended: bool


class Help(BaseModel):
    suggestion: str
    gloss: str


def roleplay_plan(db: Session, user: User, theme: str) -> dict:
    _lang, ctx = _ctx(db, user)
    system, version = analysis.prompt("roleplay")
    out = _fast(db, user, "gen_roleplay", system, f"{ctx}\nTheme: {theme}.\nWrite a scenario.", Scenario)
    plan = out.model_dump()
    plan |= {"dialog": [{"role": "ai", "text": out.opening}], "goal_reached": False, "ended": False,
             "prompt_version": version}
    return plan


def _transcript(plan: dict) -> str:
    return "\n".join(f"{'AI' if m['role'] == 'ai' else 'Learner'}: {m['text']}" for m in plan["dialog"])


def _scenario(plan: dict) -> str:
    return (f"Scenario: {plan['title']}. {plan['situation']}\nLearner's role: {plan['learner_role']}. "
            f"Your role: {plan['ai_role']}. Learner's goal: {plan['goal']}.")


def roleplay_reply(db: Session, user: User, s: StudySession, turn: Turn) -> dict:
    plan = dict(s.topic)
    dialog = [dict(m) for m in plan["dialog"]]
    if plan.get("ended"):
        from fastapi import HTTPException
        raise HTTPException(400, detail={"code": "conversation_ended", "message": "Conversation terminée."})
    dialog.append({"role": "learner", "text": turn.text, "turn_id": turn.id})
    plan["dialog"] = dialog
    _lang, ctx = _ctx(db, user)
    system, _ = analysis.prompt("roleplay")
    exchanges = sum(1 for m in dialog if m["role"] == "learner")
    out = _fast(db, user, "roleplay", system,
                f"{ctx}\n{_scenario(plan)}\nExchanges so far: {exchanges} (about {MAX_EXCHANGES} at most).\n\n"
                f"Conversation:\n{_transcript(plan)}\n\nWrite your next reply.", Reply)
    note = out.note if out.note.original.strip() and out.note.corrected.strip() else None
    if note:
        dialog[-1]["note"] = note.model_dump()
    ended = out.ended or exchanges >= MAX_EXCHANGES
    dialog.append({"role": "ai", "text": out.reply})
    plan |= {"dialog": dialog, "goal_reached": plan.get("goal_reached") or out.goal_reached, "ended": ended}
    s.topic = plan
    return {"reply": out.reply, "note": dialog[-2].get("note"), "goal_reached": plan["goal_reached"], "ended": ended}


def roleplay_help(db: Session, user: User, s: StudySession) -> dict:
    _lang, ctx = _ctx(db, user)
    system, _ = analysis.prompt("roleplay")
    out = _fast(db, user, "roleplay_help", system,
                f"{ctx}\n{_scenario(s.topic)}\n\nConversation:\n{_transcript(s.topic)}\n\nSuggest what the learner could say next.", Help)
    return out.model_dump()


def combined_turn(db: Session, user: User, s: StudySession) -> Turn:
    """Toutes les répliques de l'apprenant en un seul tour, pour l'analyse détaillée de fin."""
    existing = db.scalar(select(Turn).where(Turn.session_id == s.id, Turn.metrics["combined"].as_boolean()))
    if existing is not None:
        return existing
    learner = [m for m in s.topic["dialog"] if m["role"] == "learner"]
    if not learner:
        from fastapi import HTTPException
        raise HTTPException(400, detail={"code": "nothing_to_analyze", "message": "Aucune réplique."})
    modes = {t.mode for t in db.scalars(select(Turn).where(Turn.session_id == s.id))}
    from app.tutor.service import _next_rank
    turn = Turn(session_id=s.id, user_id=user.id, rank=_next_rank(db, s), mode="voice" if "voice" in modes else "text",
                text="\n".join(m["text"] for m in learner), words=[], metrics={"combined": True})
    db.add(turn)
    db.flush()
    return turn


def analyzed(db: Session, turn: Turn) -> bool:
    return db.scalar(select(Analysis.id).where(Analysis.turn_id == turn.id, Analysis.kind == "full")) is not None
