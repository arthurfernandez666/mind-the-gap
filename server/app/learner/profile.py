"""Points faibles d'un apprenant, pour choisir les exercices.

Version simple en attendant le calcul de maîtrise (étape 5) : erreurs récentes par compétence,
pondérées par la gravité, moins les emplois corrects. Sans données, on part des pièges connus
de la langue maternelle (docs/SPEC.md § 5 et § 7.2).
"""

from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.models import Analysis, Observation, User

WEIGHT = {"blocking": 3.0, "noticeable": 2.0, "minor": 1.0}

# Pièges typiques par langue maternelle (Swan & Smith, Learner English)
L1_PITFALLS = {
    "fr": {
        "g": ["g.tense.perfect", "g.tense.duration", "g.verb.pattern", "g.question_neg", "g.noun.count", "g.article"],
        "p": ["p.cons.th", "p.cons.h", "p.vowel.i", "p.word_stress", "p.cons.final"],
        "l": ["l.false_friend", "l.collocation", "l.phrasal"],
    },
}
DEFAULT_PITFALLS = {"g": ["g.tense.perfect", "g.verb.form", "g.article"], "p": ["p.word_stress", "p.vowel.i"], "l": ["l.collocation", "l.phrasal"]}


def weak_skills(db: Session, user: User, family: str, n: int = 3, days: int = 60) -> list[dict]:
    """Les n compétences les plus faibles d'une famille (g, l, p), avec des exemples réels."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = db.scalars(
        select(Observation).where(
            Observation.user_id == user.id,
            Observation.skill_id.like(f"{family}.%"),
            Observation.created_at >= since,
            Observation.contested.is_(False),
        )
    ).all()
    score: dict[str, float] = defaultdict(float)
    examples: dict[str, list[dict]] = defaultdict(list)
    for o in rows:
        if o.outcome == "error":
            score[o.skill_id] += WEIGHT.get(o.severity, 1.0)
            if len(examples[o.skill_id]) < 3 and o.original:
                examples[o.skill_id].append({"original": o.original, "corrected": o.corrected})
        else:
            score[o.skill_id] -= 0.5
    ranked = [k for k, v in sorted(score.items(), key=lambda kv: -kv[1]) if v > 0]
    pitfalls = L1_PITFALLS.get(user.native_language, DEFAULT_PITFALLS).get(family, [])
    for k in pitfalls:  # compléter avec les pièges connus
        if len(ranked) >= n:
            break
        if k not in ranked:
            ranked.append(k)
    return [{"skill_id": k, "score": round(score.get(k, 0.0), 1), "examples": examples.get(k, [])} for k in ranked[:n]]


def mispronounced_words(db: Session, user: User, limit: int = 8) -> list[dict]:
    """Mots signalés en prononciation par les dernières analyses."""
    results = db.scalars(
        select(Analysis.result)
        .where(Analysis.user_id == user.id, Analysis.kind == "full")
        .order_by(Analysis.created_at.desc())
        .limit(20)
    ).all()
    seen, out = set(), []
    for res in results:
        for p in (res or {}).get("pronunciation", []):
            w = p.get("word", "").lower()
            if w and w not in seen:
                seen.add(w)
                out.append({"word": p["word"], "skill_id": p.get("skill_id", "p.word")})
            if len(out) >= limit:
                return out
    return out
