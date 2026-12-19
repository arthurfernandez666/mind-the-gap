"""Banque de sujets de la séance « Raconter » (topics.yaml)."""

import random
from functools import lru_cache
from pathlib import Path

import yaml

PATH = Path(__file__).resolve().parents[2] / "topics.yaml"


@lru_cache
def bank() -> dict[str, list[dict]]:
    return yaml.safe_load(PATH.read_text(encoding="utf-8"))


def pick(theme: str, recent_ids: set[str]) -> dict:
    """Un sujet du thème, en évitant ceux faits récemment."""
    topics = bank().get(theme) or bank()["daily"]
    fresh = [t for t in topics if t["id"] not in recent_ids] or topics
    return dict(random.choice(fresh))
