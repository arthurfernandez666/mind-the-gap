"""Analyse d'une prise de parole par Claude : repérage rapide (Haiku) et analyse complète (Opus)."""

import hashlib
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, create_model

from app.learner import taxonomy

PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
LEVELS = Literal["A1", "A2", "B1", "B2", "C1", "C2"]


@lru_cache
def prompt(name: str) -> tuple[str, str]:
    """(texte, version) : la version est l'empreinte du fichier de consigne."""
    text = (PROMPTS / f"{name}.md").read_text(encoding="utf-8")
    if "{taxonomy}" in text:
        text = text.replace("{taxonomy}", taxonomy.prompt_listing())
    return text, f"{name}-{hashlib.sha256(text.encode()).hexdigest()[:8]}"


# ------------------------------------------------------------------ Schémas de sortie

class Spot(BaseModel):
    quote: str
    hint: str


class Spots(BaseModel):
    spots: list[Spot]


@lru_cache
def full_schema():
    Skill = Literal[tuple(taxonomy.skill_ids())]  # type: ignore[valid-type]
    Sound = Literal[tuple(k for k in taxonomy.skill_ids() if k.startswith("p."))]  # type: ignore[valid-type]
    Obs = create_model(
        "Observation",
        skill_id=(Skill, ...),
        outcome=(Literal["error", "correct"], ...),
        operation=(Literal["missing", "unnecessary", "replace", "word_order", "none"], ...),
        severity=(Literal["blocking", "noticeable", "minor"], ...),
        origin=(Literal["l1_transfer", "developmental", "unknown"], ...),
        original=(str, ...),
        corrected=(str, ...),
        explanation=(str, ...),
        priority=(bool, ...),
    )
    Pron = create_model("Pronunciation", word=(str, ...), skill_id=(Sound, ...), tip=(str, ...))
    CardOut = create_model(
        "CardOut",
        kind=(Literal["word", "expression", "sentence", "sound", "grammar"], ...),
        skill_id=(Skill, ...),
        front=(str, ...),
        back=(str, ...),
    )
    return create_model(
        "FullAnalysis",
        observations=(list[Obs], ...),
        natural_version=(str, ...),
        pronunciation=(list[Pron], ...),
        positives=(list[str], ...),
        cards=(list[CardOut], ...),
        cefr_estimate=(LEVELS, ...),
    )


# ------------------------------------------------------------------ Contexte envoyé

LANG_NAMES = {"en": "English", "fr": "French", "es": "Spanish", "de": "German", "it": "Italian", "pt": "Portuguese"}


def learner_context(native: str, explanation_lang: str, accent: str | None, formality: str) -> str:
    """Profil envoyé à Claude : jamais l'e-mail ni le prénom."""
    return (
        f"Learner profile: native language {LANG_NAMES.get(native, 'unknown')}; "
        f"target variety {'British' if accent == 'uk' else 'American'} English; register {formality}.\n"
        f"Explanation language: {LANG_NAMES.get(explanation_lang, 'English')}."
    )


def task_context(topic: dict, mode: str) -> str:
    questions = "; ".join(topic.get("questions", []))
    return (
        f"Task: speak about \"{topic.get('title', '')}\" ({questions}).\n"
        f"Mode: {'written (the learner typed this)' if mode == 'text' else 'spoken (speech recogniser transcript)'}."
    )


def find_span(text: str, quote: str) -> list[int] | None:
    """Position d'une citation dans le texte (insensible à la casse et à la ponctuation autour)."""
    q = quote.strip().strip(".,;:!?\"'")
    if not q:
        return None
    i = text.lower().find(q.lower())
    if i < 0:
        # tolère des espaces différents
        pattern = r"\s+".join(re.escape(part) for part in q.split())
        m = re.search(pattern, text, flags=re.IGNORECASE)
        return [m.start(), m.end()] if m else None
    return [i, i + len(q)]
