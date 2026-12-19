"""Transcription locale par faster-whisper, mot à mot, avec la confiance de chaque mot.

Whisper a tendance à « corriger » l'anglais des apprenants en transcrivant. Parades :
une consigne initiale pleine d'hésitations (il garde alors les euh et les reprises),
pas de reprise du texte précédent, et la confiance par mot pour repérer les mots douteux.
"""

import re
import threading
from functools import lru_cache

from app.config import get_settings

# Consigne d'amorce : du parler spontané, non corrigé, pour que Whisper transcrive ce qu'il entend.
INITIAL_PROMPT = "Umm, so, uh, I goed there and, like, he don't know... Hmm, let me think. Yeah."
FILLERS = {"um", "umm", "uh", "uhm", "hmm", "hm", "er", "erm", "euh", "ah", "eh", "mm"}
LONG_PAUSE = 1.0  # secondes
# Mots grammaticaux courts : souvent avalés à l'oral, ce ne sont pas des fautes de prononciation.
FUNCTION_WORDS = set(
    "a an the i you he she it we they me him her us them my your his its our their this that these those "
    "and or but so if of to in on at by for from with as is am are was were be been do does did have has had "
    "will would can could not no yes there here what who when where how why".split()
)

_lock = threading.Lock()


@lru_cache
def _model():
    from faster_whisper import WhisperModel

    s = get_settings()
    return WhisperModel(s.whisper_model, device="cpu", compute_type=s.whisper_compute_type)


def _clean(word: str) -> str:
    return re.sub(r"[^\w'-]", "", word.lower())


def metrics(words: list[dict], duration: float) -> dict:
    """Mesures de fluidité : débit (sans les hésitations), pauses longues, hésitations."""
    spoken = [w for w in words if _clean(w["w"]) and _clean(w["w"]) not in FILLERS]
    fillers = sum(1 for w in words if _clean(w["w"]) in FILLERS)
    pauses = [b["start"] - a["end"] for a, b in zip(words, words[1:]) if b["start"] - a["end"] >= LONG_PAUSE]
    speaking = (words[-1]["end"] - words[0]["start"]) if words else 0.0
    return {
        "duration_s": round(duration, 1),
        "words": len(spoken),
        "wpm": round(len(spoken) / speaking * 60) if speaking > 5 else None,
        "fillers": fillers,
        "long_pauses": len(pauses),
        # longueur moyenne des segments sans pause longue (en mots)
        "mean_run": round(len(spoken) / (len(pauses) + 1), 1) if spoken else 0,
    }


def transcribe(path: str) -> dict:
    with _lock:  # un seul calcul à la fois : le processeur est partagé
        segments, info = _model().transcribe(
            path,
            language="en",
            beam_size=5,
            word_timestamps=True,
            condition_on_previous_text=False,
            initial_prompt=INITIAL_PROMPT,
            vad_filter=True,
        )
        words = [
            {"w": w.word.strip(), "start": round(w.start, 2), "end": round(w.end, 2), "p": round(w.probability, 2)}
            for seg in segments
            for w in (seg.words or [])
            if w.word.strip()
        ]
    text = " ".join(w["w"] for w in words)
    return {"text": text, "words": words, "metrics": metrics(words, info.duration)}


def low_confidence(words: list[dict], threshold: float = 0.5) -> list[str]:
    """Mots douteux (candidats prononciation), hors hésitations et mots grammaticaux, sans doublons."""
    seen, out = set(), []
    for w in words:
        c = _clean(w["w"])
        if c and c not in FILLERS and c not in FUNCTION_WORDS and w["p"] < threshold and c not in seen:
            seen.add(c)
            out.append(c)
    return out
