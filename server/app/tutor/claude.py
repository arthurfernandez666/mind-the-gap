"""Appels à Claude : client, coût de chaque appel, budget mensuel par utilisateur.

Le client lit ANTHROPIC_API_KEY (ou la connexion `ant auth login` sur la machine).
Chaque appel enregistre ses jetons et son coût dans la table usage (aucun contenu).
Au-delà du budget mensuel, l'appli passe en mode économique (Haiku seul) au lieu de bloquer.
"""

import logging
from datetime import datetime, timezone
from functools import lru_cache

import anthropic
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.data.models import Usage, User, UserSettings

log = logging.getLogger("mind_the_gap")

# Prix en dollars par million de jetons : entrée, sortie, lecture du cache, écriture du cache (5 min).
PRICES = {
    "claude-opus-5-5": (4.0, 20.0, 0.20, 5.0),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
}


class TutorUnavailable(Exception):
    """Claude ne répond pas (clé absente, panne, crédits épuisés)."""


@lru_cache
def client() -> anthropic.Anthropic:
    key = get_settings().anthropic_api_key
    return anthropic.Anthropic(api_key=key or None, max_retries=2, timeout=90)


def cost(model: str, usage) -> float:
    p_in, p_out, p_read, p_write = PRICES.get(model, PRICES["claude-opus-5-5"])
    read = getattr(usage, "cache_read_input_tokens", 0) or 0
    write = getattr(usage, "cache_creation_input_tokens", 0) or 0
    return (usage.input_tokens * p_in + usage.output_tokens * p_out + read * p_read + write * p_write) / 1e6


def month_spend(db: Session, user_id: str) -> float:
    start = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    total = db.scalar(select(func.sum(Usage.cost_usd)).where(Usage.user_id == user_id, Usage.created_at >= start))
    return float(total or 0.0)


def budget_state(db: Session, user: User) -> dict:
    settings = db.get(UserSettings, user.id)
    budget = settings.monthly_budget_usd if settings else 5.0
    spent = month_spend(db, user.id)
    return {"spent": round(spent, 3), "budget": budget, "economy": spent >= budget, "warning": spent >= 0.8 * budget}


def pick_model(db: Session, user: User, preferred: str) -> str:
    """Le modèle demandé, ou Haiku si le budget du mois est dépassé."""
    return get_settings().model_fast if budget_state(db, user)["economy"] else preferred


def record(db: Session, user: User, call: str, model: str, usage) -> None:
    db.add(
        Usage(
            user_id=user.id,
            call=call,
            model=model,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(usage, "cache_creation_input_tokens", 0) or 0,
            cost_usd=cost(model, usage),
        )
    )


def structured(db: Session, user: User, *, call: str, model: str, system: str, prompt: str, schema, fast: bool):
    """Appel avec sortie structurée (modèle Pydantic). Renvoie l'objet validé.

    La consigne fixe (system) est mise en cache : elle n'est facturée en plein qu'une fois par période.
    """
    kwargs = {}
    if fast:
        # Repérage rapide : pas de réflexion, la latence prime.
        kwargs["thinking"] = {"type": "disabled"}
        kwargs["output_config"] = {"effort": "low"}
    else:
        kwargs["output_config"] = {"effort": get_settings().analysis_effort}
    try:
        response = client().messages.parse(
            model=model,
            max_tokens=16000,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": prompt}],
            output_format=schema,
            **kwargs,
        )
    except anthropic.APIError as exc:
        log.warning("Appel Claude %s en échec : %s", call, type(exc).__name__)
        raise TutorUnavailable(str(type(exc).__name__)) from exc
    except (anthropic.AnthropicError, TypeError) as exc:  # clé absente (TypeError), réseau
        log.warning("Appel Claude %s impossible : %s", call, type(exc).__name__)
        raise TutorUnavailable(str(type(exc).__name__)) from exc
    record(db, user, call, model, response.usage)
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise TutorUnavailable(f"stop_reason={response.stop_reason}")
    return response.parsed_output
