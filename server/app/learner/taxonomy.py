"""Taxonomie des compétences (taxonomy.yaml)."""

from functools import lru_cache
from pathlib import Path

import yaml

PATH = Path(__file__).resolve().parents[2] / "taxonomy.yaml"


@lru_cache
def load() -> dict:
    data = yaml.safe_load(PATH.read_text(encoding="utf-8"))
    return {"version": str(data["version"]), "skills": data["skills"]}


def version() -> str:
    return load()["version"]


def skill_ids(written: bool = True) -> list[str]:
    """Identifiants autorisés ; les compétences de l'écrit (w.*) seulement en mode écrit."""
    return [k for k in load()["skills"] if written or not k.startswith("w.")]


def label(skill_id: str, lang: str) -> str:
    entry = load()["skills"].get(skill_id)
    return entry.get(lang) or entry["en"] if entry else skill_id


def prompt_listing() -> str:
    return "\n".join(f"- {k}: {v['en']}" for k, v in load()["skills"].items())
