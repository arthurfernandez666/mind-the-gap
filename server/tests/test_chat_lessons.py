"""Conversation libre, débrief, cours sur mesure, réglage mains libres. Claude est simulé."""

import pytest
from conftest import auth
from test_sessions import API, setup_user, tutor  # noqa: F401  (fixture)


@pytest.fixture()
def fake(monkeypatch, tutor):
    from app.tutor import chat, claude, lessons

    full = claude.structured
    state = {"calls": [], "replies": 0}

    def structured(db, user, *, call, model, system, prompt, schema, fast):
        state["calls"].append({"call": call, "model": model, "prompt": prompt})
        if schema is chat.Opening:
            return chat.Opening(title="Ton week-end", opening="Hi! How was your weekend?")
        if schema is chat.reply_schema():
            state["replies"] += 1
            return schema(reply=f"Oh nice! Reply {state['replies']}. What else?", ended=False, score=62,
                          corrected="I went to the cinema yesterday.",
                          errors=[{"skill_id": "g.tense.perfect", "severity": "noticeable", "original": "I have went",
                                   "corrected": "I went", "explanation": "Hier est fini : prétérit."},
                                  {"skill_id": "w.spelling", "severity": "minor", "original": "cinemaa", "corrected": "cinema",
                                   "explanation": "x"}])
        if schema is chat.debrief_schema():
            return schema(
                messages=[{"index": 1, "better": "I went to the cinema yesterday.", "observations": [
                    {"skill_id": "g.tense.perfect", "outcome": "error", "operation": "replace", "severity": "noticeable",
                     "origin": "l1_transfer", "original": "I have went", "corrected": "I went", "explanation": "Prétérit."},
                    {"skill_id": "g.verb.form", "outcome": "correct", "operation": "none", "severity": "minor",
                     "origin": "unknown", "original": "went", "corrected": "went", "explanation": ""}]}],
                patterns=[{"skill_id": "g.tense.perfect", "summary": "Tu mets le present perfect avec un moment fini.", "count": 2}],
                positives=["Tu relances bien la conversation."],
                cards=[{"kind": "grammar", "skill_id": "g.tense.perfect", "front": "Hier, je suis allé…", "back": "Yesterday I went"}],
                cefr_estimate="B1",
            )
        if schema is lessons.schemas()["proposals"]:
            return schema(lessons=[
                {"title": "Present perfect ou prétérit", "skill_ids": ["g.tense.perfect"], "pattern": "Tu dis « I have went yesterday ».",
                 "why": "C'est ton erreur la plus fréquente.", "examples": [{"original": "I have went", "corrected": "I went"}], "errors": 3},
                {"title": "For / since", "skill_ids": ["g.tense.duration"], "pattern": "Since two years.",
                 "why": "Calque du français.", "examples": [{"original": "Since two years", "corrected": "For two years"}], "errors": 1},
            ])
        if schema is lessons.schemas()["lesson"]:
            return schema(
                summary="Tu emploies le present perfect avec un moment terminé.",
                why_it_happens="En français, le passé composé sert aux deux.",
                sections=[{"heading": "La règle", "text": "Moment fini : prétérit.",
                           "examples": [{"en": "I went there yesterday.", "note": "Hier : fini."}]}],
                your_mistakes=[{"original": "I have went", "corrected": "I went", "why": "Hier est fini."}],
                tips=["Si on peut demander « quand ? », prétérit."],
                exercises=[{"type": "complete", "prompt": "Yesterday I ___ (go) to work.", "answers": ["went"], "explanation": "Fini."},
                           {"type": "correct", "prompt": "I have seen him last week.", "answers": ["I saw him last week."],
                            "explanation": "Last week : fini."}],
            )
        return full(db, user, call=call, model=model, system=system, prompt=prompt, schema=schema, fast=fast)

    monkeypatch.setattr(claude, "structured", structured)
    return state


def _say(client, me, sid, text):
    turn = client.post(f"{API}/sessions/{sid}/turns/text", json={"text": text}, headers=auth(me)).json()
    return client.post(f"{API}/sessions/{sid}/reply", json={"turn_id": turn["id"]}, headers=auth(me))


def test_free_conversation_retry_and_debrief(client, fake):
    me = setup_user(client)
    s = client.post(f"{API}/sessions", json={"kind": "chat"}, headers=auth(me)).json()
    assert s["kind"] == "chat" and s["topic"]["dialog"][0]["text"] == "Hi! How was your weekend?"

    r = _say(client, me, s["id"], "I have went to the cinemaa yesterday")
    assert r.status_code == 200
    body = r.json()
    assert body["score"] == 62 and body["corrected"] == "I went to the cinema yesterday."
    # w.* (écrit) refusé : la réplique est tapée, donc permis ; mais l'erreur g.* est bien là
    assert body["errors"][0]["skill_id"] == "g.tense.perfect" and body["errors"][0]["skill"]
    assert "Reply 1" in body["reply"] and body["average"] == 62

    # Refaire le dernier échange
    r = client.post(f"{API}/sessions/{s['id']}/retry", headers=auth(me))
    assert r.status_code == 200 and r.json()["previous"]["text"] == "I have went to the cinemaa yesterday"
    assert len(r.json()["dialog"]) == 1
    r = _say(client, me, s["id"], "I went to the cinema yesterday")
    assert "Reply 2" in r.json()["reply"]
    # Une seule paire dans le fil après la reprise
    dialog = client.get(f"{API}/sessions/{s['id']}", headers=auth(me)).json()["topic"]["dialog"]
    assert [m["role"] for m in dialog] == ["ai", "learner", "ai"] and dialog[1]["text"] == "I went to the cinema yesterday"

    # Débrief : par message, types d'erreurs, fiches
    d = client.post(f"{API}/sessions/{s['id']}/debrief", headers=auth(me))
    assert d.status_code == 200
    d = d.json()
    assert d["messages"][0]["better"] == "I went to the cinema yesterday."
    assert d["messages"][0]["corrections"][0]["corrected"] == "I went"
    assert d["patterns"][0]["skill_id"] == "g.tense.perfect" and d["cards_created"] == 1
    assert [c["call"] for c in fake["calls"]].count("debrief") == 1
    # Relu tel quel, sans nouvel appel ; plus de reprise possible
    client.post(f"{API}/sessions/{s['id']}/debrief", headers=auth(me))
    assert [c["call"] for c in fake["calls"]].count("debrief") == 1
    assert client.post(f"{API}/sessions/{s['id']}/retry", headers=auth(me)).status_code == 400

    end = client.post(f"{API}/sessions/{s['id']}/end", headers=auth(me)).json()
    assert end["average"] == 62 and end["redone"] == 1


def test_debrief_replaces_live_observations(client, fake):
    from app.data import db as database
    from app.data.models import Observation

    me = setup_user(client)
    s = client.post(f"{API}/sessions", json={"kind": "chat"}, headers=auth(me)).json()
    _say(client, me, s["id"], "I have went to the cinemaa yesterday")
    with database._SessionLocal() as db:
        live = db.query(Observation).filter(Observation.origin == "live").count()
    assert live == 2
    client.post(f"{API}/sessions/{s['id']}/debrief", headers=auth(me))
    with database._SessionLocal() as db:
        assert db.query(Observation).filter(Observation.origin == "live").count() == 0
        assert db.query(Observation).filter(Observation.outcome == "error").count() == 1


def test_lessons_propose_generate_practice(client, fake):
    me = setup_user(client)
    o = client.get(f"{API}/lessons", headers=auth(me)).json()
    assert o["lessons"] == [] and not o["can_propose"]
    assert client.post(f"{API}/lessons/propose", headers=auth(me)).json()["code"] == "not_enough_data"

    # Des erreurs relevées en conversation alimentent les cours
    s = client.post(f"{API}/sessions", json={"kind": "chat"}, headers=auth(me)).json()
    for text in ("I have went there yesterday", "I have seen him last week", "Since two years I work here"):
        _say(client, me, s["id"], text)
    o = client.post(f"{API}/lessons/propose", headers=auth(me))
    assert o.status_code == 200
    lessons = o.json()["lessons"]
    assert [l["rank"] for l in lessons] == [1, 2] and lessons[0]["status"] == "proposed"
    plan_prompt = next(c["prompt"] for c in fake["calls"] if c["call"] == "lesson_plan")
    assert "I have went" in plan_prompt

    lid = lessons[0]["id"]
    g = client.post(f"{API}/lessons/{lid}/generate", headers=auth(me)).json()
    assert g["status"] == "ready" and g["content"]["sections"][0]["heading"] == "La règle" and g["exercises"] == 2
    client.post(f"{API}/lessons/{lid}/generate", headers=auth(me))
    assert [c["call"] for c in fake["calls"]].count("lesson") == 1

    # Nouvelle proposition : le cours rédigé reste, les propositions non ouvertes sont remplacées
    o = client.post(f"{API}/lessons/propose", headers=auth(me)).json()["lessons"]
    assert sum(1 for l in o if l["id"] == lid) == 1 and len(o) == 3

    p = client.post(f"{API}/lessons/{lid}/practice", headers=auth(me)).json()
    assert p["kind"] == "grammar" and p["topic"]["lesson_id"] == lid and len(p["topic"]["items"]) == 2
    client.post(f"{API}/sessions/{p['id']}/answers", json={"step": "item", "index": 0, "text": "went"}, headers=auth(me))
    client.post(f"{API}/sessions/{p['id']}/end", headers=auth(me))
    done = client.get(f"{API}/lessons/{lid}", headers=auth(me)).json()
    assert done["status"] == "done" and done["score"] == 1.0 and done["errors_since"] == 0


def test_lessons_are_private(client, fake):
    admin = setup_user(client)
    other = setup_user(client, "other@example.com", admin)
    s = client.post(f"{API}/sessions", json={"kind": "chat"}, headers=auth(admin)).json()
    for text in ("I have went", "I have went again", "I have went once more"):
        _say(client, admin, s["id"], text)
    lid = client.post(f"{API}/lessons/propose", headers=auth(admin)).json()["lessons"][0]["id"]
    assert client.get(f"{API}/lessons/{lid}", headers=auth(other)).status_code == 404
    assert client.post(f"{API}/lessons/{lid}/generate", headers=auth(other)).status_code == 404
    assert client.get(f"{API}/lessons", headers=auth(other)).json()["lessons"] == []


def test_hands_free_setting(client):
    me = setup_user(client)
    r = client.patch(f"{API}/me/settings", json={"hands_free": True, "silence_seconds": 2.5}, headers=auth(me))
    assert r.status_code == 200
    s = client.get(f"{API}/me", headers=auth(me)).json()["settings"]
    assert s["hands_free"] is True and s["silence_seconds"] == 2.5
    assert client.patch(f"{API}/me/settings", json={"silence_seconds": 10}, headers=auth(me)).status_code == 422
