"""Séances Vocabulaire, Grammaire ciblée et Prononciation. Claude et Whisper sont simulés."""

import pytest
from conftest import auth
from test_sessions import API, setup_user


@pytest.fixture()
def gen(monkeypatch):
    from app.speech import transcribe as speech
    from app.tutor import claude, exercises

    calls = []
    state = {"heard": "", "verdict": True}

    def fake_structured(db, user, *, call, model, system, prompt, schema, fast):
        calls.append({"call": call, "model": model, "prompt": prompt})
        if schema is exercises.Verdict:
            return exercises.Verdict(correct=state["verdict"], corrected="I have lived here for two years.", feedback="Durée : for.")
        sch = exercises.schemas()
        if schema is sch["vocabulary"]:
            return schema(items=[{"answer": "meet a deadline", "cue": "respecter un délai", "example": "We met the deadline.",
                                  "skill_id": "l.collocation"}] * 6)
        if schema is sch["grammar"]:
            return schema(title="For / since", rule="for + durée", example="I've lived here for two years.", items=[
                {"type": "correct", "prompt": "Correct: I live here since two years.", "answers": ["I have lived here for two years"],
                 "explanation": "Durée : present perfect + for."},
            ] * 6)
        return schema(pairs=[{"a": "ship", "b": "sheep", "focus": "/ɪ/ vs /iː/"}] * 4,
                      words=[{"word": "office", "syllables": ["of", "fice"], "stressed": 0, "tip": "Accent au début."}] * 4,
                      sentences=["The sheep is on the ship."] * 2)

    monkeypatch.setattr(claude, "structured", fake_structured)
    monkeypatch.setattr(speech, "transcribe", lambda path: {
        "text": state["heard"],
        "words": [{"w": w, "start": 0, "end": 0.3, "p": 0.1 if w.strip(".") == "ship" else 0.9} for w in state["heard"].split()],
        "metrics": {"duration_s": 3.0, "words": 1, "wpm": 100, "fillers": 0, "long_pauses": 0},
    })
    state["calls"] = calls
    return state


def test_vocabulary_recall_and_sentence(client, gen):
    me = setup_user(client)
    s = client.post(f"{API}/sessions", json={"kind": "vocabulary"}, headers=auth(me)).json()
    assert len(s["topic"]["items"]) == 6 and gen["calls"][0]["model"] == "claude-haiku-5-5"
    assert "Theme: tech" in gen["calls"][0]["prompt"]

    gen["heard"] = "I think meet the deadline"
    r = client.post(f"{API}/sessions/{s['id']}/answers/audio", data={"step": "recall", "index": 0, "duration_ms": 2000},
                    files={"audio": ("a.m4a", b"x", "audio/mp4")}, headers=auth(me)).json()
    assert r["result"] == "partial" and r["expected"] == "meet a deadline"
    assert client.get(f"{API}/today", headers=auth(me)).json()["cards_due"] == 1  # mot raté -> fiche

    r = client.post(f"{API}/sessions/{s['id']}/answers", json={"step": "recall", "index": 1, "text": "Meet a deadline!", "duration_ms": 1500},
                    headers=auth(me)).json()
    assert r["result"] == "correct" and r["rating"] == 4
    r = client.post(f"{API}/sessions/{s['id']}/answers", json={"step": "sentence", "index": 1, "text": "We must meet the deadline."},
                    headers=auth(me)).json()
    assert r["result"] == "correct"
    end = client.post(f"{API}/sessions/{s['id']}/end", headers=auth(me)).json()
    assert end["correct"] == 2 and end["errors"] == 1 and end["attempts"] == []


def test_grammar_exact_then_judged(client, gen):
    me = setup_user(client)
    s = client.post(f"{API}/sessions", json={"kind": "grammar"}, headers=auth(me)).json()
    assert s["topic"]["skill_id"].startswith("g.") and s["topic"]["rule"]
    n = len(gen["calls"])
    r = client.post(f"{API}/sessions/{s['id']}/answers", json={"step": "item", "index": 0, "text": "I've lived here for two years."},
                    headers=auth(me)).json()
    assert r["result"] == "correct" and len(gen["calls"]) == n  # bonne réponse exacte : pas d'appel
    gen["verdict"] = False
    r = client.post(f"{API}/sessions/{s['id']}/answers", json={"step": "item", "index": 1, "text": "I live here since two years."},
                    headers=auth(me)).json()
    assert r["result"] == "wrong" and r["feedback"] and gen["calls"][-1]["call"] == "judge"
    assert client.post(f"{API}/sessions/{s['id']}/answers", json={"step": "item", "index": 7, "text": "x"},
                       headers=auth(me)).status_code == 400


def test_pronunciation_pairs_words_and_privacy(client, gen):
    me = setup_user(client)
    s = client.post(f"{API}/sessions", json={"kind": "pronunciation"}, headers=auth(me)).json()
    r = client.post(f"{API}/sessions/{s['id']}/answers", json={"step": "pair", "index": 0, "text": "sheep", "played": "ship"},
                    headers=auth(me)).json()
    assert r == {"result": "wrong", "expected": "ship"}
    gen["heard"] = "The sheep is on the ship."
    r = client.post(f"{API}/sessions/{s['id']}/answers/audio", data={"step": "sentence", "index": 0},
                    files={"audio": ("a.m4a", b"x", "audio/mp4")}, headers=auth(me)).json()
    assert [w["status"] for w in r["words"]] == ["ok", "ok", "ok", "ok", "ok", "unclear"]
    gen["heard"] = "office"
    r = client.post(f"{API}/sessions/{s['id']}/answers/audio", data={"step": "word", "index": 0},
                    files={"audio": ("a.m4a", b"x", "audio/mp4")}, headers=auth(me)).json()
    assert r["result"] == "correct" and r["score"] == 1.0

    other = setup_user(client, "friend@example.com", me)
    assert client.post(f"{API}/sessions/{s['id']}/answers", json={"step": "word", "index": 0, "text": "x"},
                       headers=auth(other)).status_code == 404


def test_exercise_generation_unavailable(client, gen, monkeypatch):
    from app.tutor import claude

    def down(*a, **k):
        raise claude.TutorUnavailable("down")

    monkeypatch.setattr(claude, "structured", down)
    me = setup_user(client)
    r = client.post(f"{API}/sessions", json={"kind": "grammar"}, headers=auth(me))
    assert r.status_code == 503 and r.json()["code"] == "tutor_unavailable"


def test_local_checks():
    from app.tutor import exercises as e

    assert e.recall_check("we have to meet the deadline", "to meet a deadline") == "partial"
    assert e.recall_check("make a mistake", "make a mistake") == "correct"
    assert e.recall_check("do an error", "make a mistake") == "wrong"
    assert e.exact_match("I don't know.", ["I do not know"])
    assert e.rating_for("correct", 1000) == 4 and e.rating_for("correct", 8000) == 3 and e.rating_for("wrong", 100) == 1
