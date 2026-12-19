"""Conversation libre : un vrai échange avec l'IA, corrigé message par message, puis repris en détail.

Pendant l'échange, Haiku répond et évalue chaque message (score, erreurs, version corrigée) en un seul
appel, pour rester rapide. Le dernier échange peut être refait. À la fin, Opus reprend toute la
conversation (débrief) : ses observations remplacent celles, provisoires, relevées en direct.
"""

from functools import lru_cache
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, create_model
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.data.models import Analysis, Observation, StudySession, Turn, User
from app.learner import cards, taxonomy
from app.tutor import analysis, claude
from app.tutor.practice import _ctx, _fast

MAX_EXCHANGES = 30
LIVE = "live"  # origine des observations provisoires relevées en direct


class Opening(BaseModel):
    title: str
    opening: str


def _skill():
    return Literal[tuple(taxonomy.skill_ids())]  # type: ignore[valid-type]


@lru_cache
def reply_schema():
    LiveError = create_model(
        "LiveError",
        skill_id=(_skill(), ...),
        severity=(Literal["blocking", "noticeable", "minor"], ...),
        original=(str, ...),
        corrected=(str, ...),
        explanation=(str, ...),
    )
    return create_model(
        "ChatReply", reply=(str, ...), ended=(bool, ...), errors=(list[LiveError], ...), corrected=(str, ...), score=(int, ...)
    )


@lru_cache
def debrief_schema():
    Obs = create_model(
        "DebriefObservation",
        skill_id=(_skill(), ...),
        outcome=(Literal["error", "correct"], ...),
        operation=(Literal["missing", "unnecessary", "replace", "word_order", "none"], ...),
        severity=(Literal["blocking", "noticeable", "minor"], ...),
        origin=(Literal["l1_transfer", "developmental", "unknown"], ...),
        original=(str, ...),
        corrected=(str, ...),
        explanation=(str, ...),
    )
    Message = create_model("DebriefMessage", index=(int, ...), better=(str, ...), observations=(list[Obs], ...))
    Pattern = create_model("Pattern", skill_id=(_skill(), ...), summary=(str, ...), count=(int, ...))
    CardOut = create_model(
        "DebriefCard",
        kind=(Literal["word", "expression", "sentence", "sound", "grammar"], ...),
        skill_id=(_skill(), ...),
        front=(str, ...),
        back=(str, ...),
    )
    return create_model(
        "Debrief",
        messages=(list[Message], ...),
        patterns=(list[Pattern], ...),
        positives=(list[str], ...),
        cards=(list[CardOut], ...),
        cefr_estimate=(analysis.LEVELS, ...),
    )


def _mode_line(db: Session, s: StudySession) -> tuple[str, bool]:
    modes = {t.mode for t in db.scalars(select(Turn).where(Turn.session_id == s.id))}
    written = bool(modes) and "voice" not in modes
    line = "Mode: written (the learner typed)." if written else "Mode: spoken (speech recogniser transcript)."
    return line, written


def _transcript(dialog: list[dict], numbered: bool = False) -> str:
    lines, n = [], 0
    for m in dialog:
        if m["role"] == "ai":
            lines.append(f"AI: {m['text']}")
        else:
            n += 1
            lines.append(f"Learner #{n}: {m['text']}" if numbered else f"Learner: {m['text']}")
    return "\n".join(lines)


def _learner(dialog: list[dict]) -> list[dict]:
    return [m for m in dialog if m["role"] == "learner"]


def average(dialog: list[dict]) -> int | None:
    scores = [m["score"] for m in _learner(dialog) if m.get("score") is not None]
    return round(sum(scores) / len(scores)) if scores else None


# ------------------------------------------------------------------ Pendant la conversation

def chat_plan(db: Session, user: User, theme: str) -> dict:
    _lang, ctx = _ctx(db, user)
    system, version = analysis.prompt("chat")
    out = _fast(db, user, "gen_chat", system, f"{ctx}\nTheme: {theme}.\nStart the conversation.", Opening)
    return {"title": out.title, "dialog": [{"role": "ai", "text": out.opening}], "ended": False, "redone": 0,
            "prompt_version": version}


def chat_reply(db: Session, user: User, s: StudySession, turn: Turn) -> dict:
    plan = dict(s.topic)
    if plan.get("ended"):
        raise HTTPException(400, detail={"code": "conversation_ended", "message": "Conversation terminée."})
    dialog = [dict(m) for m in plan["dialog"]]
    entry = {"role": "learner", "text": turn.text, "turn_id": turn.id}
    dialog.append(entry)
    lang, ctx = _ctx(db, user)
    system, _ = analysis.prompt("chat")
    exchanges = len(_learner(dialog))
    mode = "Mode: written (the learner typed)." if turn.mode == "text" else "Mode: spoken (speech recogniser transcript)."
    out = _fast(db, user, "chat", system,
                f"{ctx}\n{mode}\nExchanges so far: {exchanges}.\n\nConversation:\n{_transcript(dialog)}\n\n"
                "Reply, then assess the learner's last message.", reply_schema())

    allowed = set(taxonomy.skill_ids(written=turn.mode == "text"))
    errors = []
    for e in out.errors[:4]:
        if e.skill_id not in allowed or not e.original.strip():
            continue
        db.add(Observation(user_id=user.id, turn_id=turn.id, skill_id=e.skill_id, outcome="error", operation="replace",
                           severity=e.severity, origin=LIVE, original=e.original, corrected=e.corrected,
                           explanation=e.explanation))
        errors.append({"skill_id": e.skill_id, "skill": taxonomy.label(e.skill_id, lang), "severity": e.severity,
                       "original": e.original, "corrected": e.corrected, "explanation": e.explanation})
    score = max(0, min(100, out.score))
    corrected = out.corrected.strip()
    if corrected.lower().strip(" .!?") == turn.text.lower().strip(" .!?"):
        corrected = ""
    entry |= {"score": score, "corrected": corrected, "errors": errors}
    ended = out.ended or exchanges >= MAX_EXCHANGES
    dialog.append({"role": "ai", "text": out.reply})
    plan |= {"dialog": dialog, "ended": ended}
    s.topic = plan
    return {"turn_id": turn.id, "score": score, "corrected": corrected, "errors": errors, "reply": out.reply,
            "ended": ended, "average": average(dialog)}


def chat_retry(db: Session, user: User, s: StudySession) -> dict:
    """Refaire le dernier échange : la réplique de l'apprenant et la réponse de l'IA sont retirées.

    Les erreurs relevées sur la tentative restent comptées : elles ont bien été faites.
    """
    plan = dict(s.topic)
    dialog = [dict(m) for m in plan["dialog"]]
    if plan.get("debrief") or len(dialog) < 3 or dialog[-1]["role"] != "ai" or dialog[-2]["role"] != "learner":
        raise HTTPException(400, detail={"code": "nothing_to_retry", "message": "Rien à refaire."})
    dialog.pop()
    previous = dialog.pop()
    plan |= {"dialog": dialog, "ended": False, "redone": plan.get("redone", 0) + 1}
    s.topic = plan
    return {"previous": previous, "dialog": dialog, "average": average(dialog)}


# ------------------------------------------------------------------ Débrief

def debrief(db: Session, user: User, s: StudySession) -> dict:
    """Reprise détaillée de toute la conversation par Opus (ou Haiku en mode économique)."""
    plan = dict(s.topic)
    if plan.get("debrief"):
        return plan["debrief"]
    dialog = plan["dialog"]
    learner = _learner(dialog)
    if not learner:
        raise HTTPException(400, detail={"code": "nothing_to_analyze", "message": "Aucune réplique."})
    lang, ctx = _ctx(db, user)
    mode, written = _mode_line(db, s)
    budget = claude.budget_state(db, user)
    model = claude.pick_model(db, user, get_settings().model_analysis)
    system, version = analysis.prompt("debrief")
    out = claude.structured(
        db, user, call="debrief", model=model, system=system, fast=False, schema=debrief_schema(),
        prompt=f"{ctx}\n{mode}\n\nConversation (learner messages numbered from 1):\n{_transcript(dialog, numbered=True)}",
    )

    # Les observations de l'analyse détaillée remplacent celles relevées en direct sur ces répliques.
    turn_ids = [m["turn_id"] for m in learner]
    db.execute(delete(Observation).where(Observation.turn_id.in_(turn_ids), Observation.origin == LIVE))
    allowed = set(taxonomy.skill_ids(written=written))
    by_index = {m.index: m for m in out.messages}
    messages = []
    for i, m in enumerate(learner, start=1):
        found = by_index.get(i)
        corrections = []
        for o in (found.observations if found else []):
            if o.skill_id not in allowed:
                continue
            obs = Observation(user_id=user.id, turn_id=m["turn_id"], skill_id=o.skill_id, outcome=o.outcome,
                              operation=o.operation, severity=o.severity, origin=o.origin, original=o.original,
                              corrected=o.corrected, explanation=o.explanation,
                              priority=o.outcome == "error" and o.severity != "minor")
            db.add(obs)
            db.flush()
            if o.outcome == "error":
                corrections.append({"id": obs.id, "skill_id": o.skill_id, "skill": taxonomy.label(o.skill_id, lang),
                                    "severity": o.severity, "original": o.original, "corrected": o.corrected,
                                    "explanation": o.explanation})
        messages.append({"index": i, "text": m["text"], "score": m.get("score"), "better": found.better if found else "",
                         "corrections": corrections})
    created = 0
    for c in out.cards[:5]:
        if c.skill_id in allowed and cards.create(db, user, skill_id=c.skill_id, kind=c.kind, front=c.front, back=c.back):
            created += 1
    result = {
        "messages": messages,
        "patterns": [{"skill_id": p.skill_id, "skill": taxonomy.label(p.skill_id, lang), "summary": p.summary,
                      "count": p.count} for p in out.patterns[:3] if p.skill_id in allowed],
        "positives": out.positives[:3],
        "average": average(dialog),
        "errors": sum(len(m["corrections"]) for m in messages),
        "cards_created": created,
        "cefr_estimate": out.cefr_estimate,
        "economy": model != get_settings().model_analysis,
        "budget_warning": budget["warning"],
    }
    db.add(Analysis(turn_id=learner[-1]["turn_id"], user_id=user.id, kind="debrief", model=model, prompt_version=version,
                    taxonomy_version=taxonomy.version(), result=result))
    plan |= {"debrief": result, "ended": True}
    s.topic = plan
    return result
