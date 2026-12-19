"""Fluidité 4/3/2, Écouter et reformuler, Conversation. Claude et Whisper sont simulés."""

import pytest
from conftest import auth
from test_sessions import API, setup_user, tutor  # noqa: F401  (fixture)


@pytest.fixture()
def fake(monkeypatch, tutor):
    """Ajoute les schémas de l'étape 4 au faux Claude de test_sessions (qui gère l'analyse complète)."""
    from app.speech import transcribe as speech
    from app.tutor import claude, exercises, practice

    full = claude.structured
    state = {"calls": [], "ended": False, "wpm": iter([90, 105, 120])}

    def structured(db, user, *, call, model, system, prompt, schema, fast):
        state["calls"].append({"call": call, "model": model, "prompt": prompt})
        if schema is practice.Remarks:
            return practice.Remarks(remarks=["Ton débit est passé de 90 à 120 mots/min.", "Moins de pauses : bravo."])
        if schema is practice.Passage:
            return practice.Passage(title="Server outage", text="Hi team, quick update. The main server went down at nine. "
                                    "We've moved traffic to the backup and we'll restart it tonight.",
                                    questions=[{"question": "When did the server go down?", "answers": ["at nine", "nine"]},
                                               {"question": "What will they do tonight?", "answers": ["restart the server"]}],
                                    key_points=["The main server went down at nine.", "Traffic moved to the backup.",
                                                "They will restart it tonight."])
        if schema is practice.Coverage:
            return practice.Coverage(covered=[0, 2, 7], feedback="Bien, il manque la sauvegarde.")
        if schema is practice.WordCards:
            return practice.WordCards(cards=[{"word": "outage", "meaning": "panne", "example": "a server outage"}])
        if schema is practice.Scenario:
            return practice.Scenario(title="Remise", situation="Tu renouvelles un contrat.", learner_role="client",
                                     ai_role="commercial", goal="Obtenir 10 % de remise", opening="Hi! Ready to renew?")
        if schema is practice.Reply:
            return practice.Reply(reply="I could do 5%.", note={"original": "I want discount", "corrected": "I'd like a discount"},
                                  goal_reached=False, ended=state["ended"])
        if schema is practice.Help:
            return practice.Help(suggestion="Could you do ten percent?", gloss="Tu pourrais faire 10 % ?")
        if schema is exercises.Verdict:
            return exercises.Verdict(correct=True, corrected="", feedback="Oui.")
        return full(db, user, call=call, model=model, system=system, prompt=prompt, schema=schema, fast=fast)

    def transcribe(path):
        wpm = next(state["wpm"], 120)
        return {"text": "Yesterday I have went to the office.", "words": [{"w": "Yesterday", "start": 0, "end": 1, "p": 0.9}],
                "metrics": {"duration_s": 100.0, "words": 150, "wpm": wpm, "fillers": 3, "long_pauses": 4, "mean_run": 30}}

    monkeypatch.setattr(claude, "structured", structured)
    monkeypatch.setattr(speech, "transcribe", transcribe)
    return state


def audio():
    return {"audio": ("a.m4a", b"x", "audio/mp4")}


def test_fluency_three_rounds_and_remarks(client, fake):
    me = setup_user(client)
    s = client.post(f"{API}/sessions", json={"kind": "fluency"}, headers=auth(me)).json()
    assert s["topic"]["rounds"] == [240, 180, 120] and s["topic"]["title"]
    for _ in range(3):
        assert client.post(f"{API}/sessions/{s['id']}/turns/audio", files=audio(), headers=auth(me)).status_code == 200
    end = client.post(f"{API}/sessions/{s['id']}/end", headers=auth(me)).json()
    assert [r["wpm"] for r in end["rounds"]] == [90, 105, 120]
    assert len(end["remarks"]) == 2 and len(end["attempts"]) == 3
    assert not [c for c in fake["calls"] if c["call"] == "analysis"]  # aucune correction pendant la fluidité


def test_listen_questions_retell_and_words(client, fake):
    me = setup_user(client)
    s = client.post(f"{API}/sessions", json={"kind": "listen"}, headers=auth(me)).json()
    assert len(s["topic"]["questions"]) == 2 and s["topic"]["key_points"]
    n = len(fake["calls"])
    r = client.post(f"{API}/sessions/{s['id']}/answers", json={"step": "question", "index": 0, "text": "At nine."}, headers=auth(me)).json()
    assert r["result"] == "correct" and len(fake["calls"]) == n  # réponse attendue : pas d'appel
    r = client.post(f"{API}/sessions/{s['id']}/answers", json={"step": "question", "index": 1, "text": "They reboot it"},
                    headers=auth(me)).json()
    assert r["result"] == "correct" and fake["calls"][-1]["call"] == "judge"
    r = client.post(f"{API}/sessions/{s['id']}/answers/audio", data={"step": "retell", "index": 0}, files=audio(), headers=auth(me)).json()
    assert r["covered"] == [0, 2] and r["turn_id"]  # index hors liste ignoré
    detail = client.post(f"{API}/turns/{r['turn_id']}/analysis", headers=auth(me)).json()
    assert detail["corrections"]
    assert "Passage heard" in [c for c in fake["calls"] if c["call"] == "analysis"][-1]["prompt"]
    assert client.post(f"{API}/sessions/{s['id']}/words", json={"words": ["outage"]}, headers=auth(me)).json() == {"cards_created": 1}


def test_roleplay_conversation_and_feedback(client, fake):
    me = setup_user(client)
    s = client.post(f"{API}/sessions", json={"kind": "roleplay"}, headers=auth(me)).json()
    assert s["topic"]["dialog"] == [{"role": "ai", "text": "Hi! Ready to renew?"}] and s["topic"]["goal"]
    t = client.post(f"{API}/sessions/{s['id']}/turns/text", json={"text": "Yes but I want discount."}, headers=auth(me)).json()
    r = client.post(f"{API}/sessions/{s['id']}/reply", json={"turn_id": t["id"]}, headers=auth(me)).json()
    assert r["reply"] == "I could do 5%." and r["note"]["corrected"] == "I'd like a discount" and not r["ended"]
    assert "Learner: Yes but I want discount." in fake["calls"][-1]["prompt"]
    assert client.post(f"{API}/sessions/{s['id']}/help", headers=auth(me)).json()["suggestion"]
    fake["ended"] = True
    t2 = client.post(f"{API}/sessions/{s['id']}/turns/audio", files=audio(), headers=auth(me)).json()
    assert client.post(f"{API}/sessions/{s['id']}/reply", json={"turn_id": t2["id"]}, headers=auth(me)).json()["ended"]
    assert client.post(f"{API}/sessions/{s['id']}/reply", json={"turn_id": t2["id"]}, headers=auth(me)).status_code == 400
    fb = client.post(f"{API}/sessions/{s['id']}/feedback", headers=auth(me)).json()
    assert fb["goal"] == "Obtenir 10 % de remise" and fb["corrections"]
    prompt = [c for c in fake["calls"] if c["call"] == "analysis"][-1]["prompt"]
    assert "Yes but I want discount.\nYesterday I have went" in prompt and "role-play" in prompt
    n = len(fake["calls"])
    assert client.post(f"{API}/sessions/{s['id']}/feedback", headers=auth(me)).json()["turn_id"] == fb["turn_id"]
    assert len(fake["calls"]) == n  # analyse gardée
    end = client.post(f"{API}/sessions/{s['id']}/end", headers=auth(me)).json()
    assert end["turns"] == 2 and end["goal_reached"] is False


def test_step4_routes_check_kind_and_owner(client, fake):
    me = setup_user(client)
    s = client.post(f"{API}/sessions", json={"kind": "listen"}, headers=auth(me)).json()
    assert client.post(f"{API}/sessions/{s['id']}/help", headers=auth(me)).status_code == 400
    other = setup_user(client, "friend@example.com", me)
    assert client.post(f"{API}/sessions/{s['id']}/words", json={"words": ["x"]}, headers=auth(other)).status_code == 404
