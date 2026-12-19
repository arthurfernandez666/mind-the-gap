"""Séances d'exercices : Vocabulaire, Grammaire ciblée, Prononciation.

Le contenu est généré par Haiku au début de la séance (docs/SPEC.md § 9 quater), à partir des points
faibles de l'apprenant et de son thème. Les réponses sont vérifiées d'abord localement (rapide et
gratuit), puis par Haiku seulement quand la réponse n'est pas exactement celle attendue.
"""

import difflib
import re
from functools import lru_cache
from typing import Literal

from pydantic import BaseModel, create_model
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import service as auth_service
from app.config import get_settings
from app.data.models import Analysis, Card, User
from app.learner import profile, taxonomy
from app.tutor import analysis, claude

KINDS = ("vocabulary", "grammar", "pronunciation")
LEVEL_DEFAULT = "B1"


# ------------------------------------------------------------------ Schémas

def _ids(prefix: str):
    return Literal[tuple(k for k in taxonomy.skill_ids() if k.startswith(prefix))]  # type: ignore[valid-type]


@lru_cache
def schemas() -> dict:
    VocabItem = create_model("VocabItem", answer=(str, ...), cue=(str, ...), example=(str, ...), skill_id=(_ids("l."), ...))
    GrammarItem = create_model(
        "GrammarItem",
        type=(Literal["transform", "correct", "complete", "translate"], ...),
        prompt=(str, ...),
        answers=(list[str], ...),
        explanation=(str, ...),
    )
    Pair = create_model("Pair", a=(str, ...), b=(str, ...), focus=(str, ...))
    Word = create_model("Word", word=(str, ...), syllables=(list[str], ...), stressed=(int, ...), tip=(str, ...))
    return {
        "vocabulary": create_model("VocabSet", items=(list[VocabItem], ...)),
        "grammar": create_model(
            "GrammarSet", title=(str, ...), rule=(str, ...), example=(str, ...), items=(list[GrammarItem], ...)
        ),
        "pronunciation": create_model(
            "PronSet", pairs=(list[Pair], ...), words=(list[Word], ...), sentences=(list[str], ...)
        ),
    }


class Verdict(BaseModel):
    correct: bool
    corrected: str
    feedback: str


# ------------------------------------------------------------------ Génération

def _level(db: Session, user: User) -> str:
    last = db.scalar(
        select(Analysis.result).where(Analysis.user_id == user.id, Analysis.kind == "full").order_by(Analysis.created_at.desc())
    )
    return (last or {}).get("cefr_estimate") or LEVEL_DEFAULT


def generate(db: Session, user: User, kind: str, theme: str) -> dict:
    settings = auth_service.ensure_settings(db, user)
    lang = settings.explanation_lang or "en"
    ctx = analysis.learner_context(user.native_language, lang, settings.accent, settings.formality)
    theme_name = theme
    lines = [ctx, f"Level: {_level(db, user)}.", f"Theme: {theme_name}."]
    plan: dict = {"theme": theme}

    if kind == "vocabulary":
        known = db.scalars(select(Card.back).where(Card.user_id == user.id).limit(60)).all()
        due = db.scalars(
            select(Card).where(Card.user_id == user.id, Card.kind.in_(["word", "expression"])).order_by(Card.due).limit(3)
        ).all()
        weak = profile.weak_skills(db, user, "l", 2)
        lines += [
            f"Write a vocabulary set of {6 - len(due)} items.",
            f"Vocabulary skills to favour: {', '.join(w['skill_id'] for w in weak)}.",
            f"Already on cards (avoid): {'; '.join(known) or 'none'}.",
        ]
        items = [{"cue": c.front, "answer": c.back, "example": c.note, "skill_id": c.skill_id, "card_id": c.id} for c in due]
    elif kind == "grammar":
        weak = profile.weak_skills(db, user, "g", 1)[0]
        examples = "; ".join(f"\"{e['original']}\" -> \"{e['corrected']}\"" for e in weak["examples"]) or "none yet"
        lines += [
            f"Write a grammar set on the skill {weak['skill_id']} ({taxonomy.label(weak['skill_id'], 'en')}).",
            f"The learner's real mistakes on this point: {examples}.",
        ]
        plan["skill_id"] = weak["skill_id"]
        items = []
    else:
        weak = profile.weak_skills(db, user, "p", 2)
        words = profile.mispronounced_words(db, user)
        lines += [
            "Write a pronunciation set.",
            f"Target skills: {', '.join(f'{w['skill_id']} ({taxonomy.label(w['skill_id'], 'en')})' for w in weak)}.",
            f"The learner's mispronounced words: {', '.join(w['word'] for w in words) or 'none yet'}.",
        ]
        plan["skills"] = [w["skill_id"] for w in weak]
        items = []

    system, version = analysis.prompt("exercises")
    out = claude.structured(
        db, user, call=f"gen_{kind}", model=get_settings().model_fast, system=system, fast=True,
        schema=schemas()[kind], prompt="\n".join(lines),
    )
    data = out.model_dump()
    if kind == "vocabulary":
        plan["items"] = (items + data["items"])[:6]
    elif kind == "grammar":
        plan |= {k: data[k] for k in ("title", "rule", "example")}
        plan["items"] = data["items"][:8]
    else:
        plan |= {"pairs": data["pairs"][:4], "words": data["words"][:4], "sentences": data["sentences"][:2]}
    plan["prompt_version"] = version
    return plan


# ------------------------------------------------------------------ Vérification locale

CONTRACTIONS = [
    (r"n't\b", " not"), (r"'ve\b", " have"), (r"'re\b", " are"), (r"'m\b", " am"), (r"'ll\b", " will"), (r"\bcan not\b", "cannot"),
    (r"\bwon not\b", "will not"),
]


def normalize(text: str) -> str:
    t = text.lower().replace("’", "'")
    t = t.replace("won't", "will not").replace("can't", "cannot")
    for pattern, repl in CONTRACTIONS:
        t = re.sub(pattern, repl, t)
    t = re.sub(r"[^\w' ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _strip_lead(t: str) -> str:
    return re.sub(r"^(to|a|an|the) ", "", t)


def recall_check(heard: str, answer: str) -> str:
    """'correct', 'partial' ou 'wrong' : la cible est-elle dans ce qui a été dit ?"""
    h, a = f" {normalize(heard)} ", _strip_lead(normalize(answer))
    if a and f" {a} " in h:
        return "correct"
    words = [w for w in a.split() if len(w) > 2]
    found = sum(1 for w in words if f" {w} " in h)
    return "partial" if words and found * 2 >= len(words) else "wrong"


def exact_match(heard: str, answers: list[str]) -> bool:
    h = normalize(heard)
    return any(normalize(a) and (h == normalize(a) or f" {normalize(a)} " in f" {h} ") for a in answers)


UNCLEAR_BELOW = 0.25


def pronunciation_check(expected: str, words: list[dict]) -> dict:
    """Compare la phrase attendue aux mots reconnus : ok, douteux (reconnu mais peu sûr) ou manqué.

    Whisper mesure l'intelligibilité, pas la prononciation : un mot reconnu compte comme réussi ;
    une confiance basse le signale seulement (elle l'est souvent sur un mot isolé, même bien dit).
    """
    exp = normalize(expected).split()
    heard = [(normalize(w["w"]), w.get("p", 1.0)) for w in words]
    heard = [(w, p) for w, p in heard if w]
    sm = difflib.SequenceMatcher(a=exp, b=[w for w, _ in heard], autojunk=False)
    status = ["missed"] * len(exp)
    for block in sm.get_matching_blocks():
        for i in range(block.size):
            p = heard[block.b + i][1]
            status[block.a + i] = "ok" if p >= UNCLEAR_BELOW else "unclear"
    ok = sum(1 for s in status if s != "missed")
    return {"words": [{"w": w, "status": s} for w, s in zip(exp, status)], "score": round(ok / len(exp), 2) if exp else 0.0}


def rating_for(result: str, duration_ms: int | None) -> int:
    """Note FSRS déduite de la justesse et du temps de réponse."""
    if result == "wrong":
        return 1
    if result == "partial":
        return 2
    return 4 if duration_ms is not None and duration_ms < 3000 else 3


# ------------------------------------------------------------------ Vérification par Haiku

JUDGE_SYSTEM = (
    "You check one short answer from an English learner to an exercise. The answer may come from a speech "
    "recogniser: ignore punctuation, capital letters and fillers. Accept any answer that is correct, natural and "
    "fits the exercise, even if it differs from the expected answers. corrected: the best correct version of what "
    "the learner tried to say (the learner's answer itself if it is correct). feedback: one short sentence in the "
    "explanation language: say what was wrong and why, or confirm briefly. In French, address the learner with "
    "\"tu\", never \"vous\"."
)


def judge(db: Session, user: User, task: str, expected: list[str], answer: str) -> Verdict:
    settings = auth_service.ensure_settings(db, user)
    lang = analysis.LANG_NAMES.get(settings.explanation_lang or "en", "English")
    return claude.structured(
        db, user, call="judge", model=get_settings().model_fast, system=JUDGE_SYSTEM, fast=True, schema=Verdict,
        prompt=f"Explanation language: {lang}.\nExercise: {task}\nExpected answers: {' | '.join(expected) or 'any correct answer'}\nLearner's answer: {answer}",
    )
