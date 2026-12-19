"""Séance « Raconter », analyses et fiches. Claude et Whisper sont simulés."""

import pytest
from conftest import auth, login_admin, token_from_link

API = "/api/v1"
TEXT = "Yesterday I have went to the office. Since two years we work on this project."


@pytest.fixture()
def tutor(monkeypatch):
    """Simule Claude et la transcription ; garde la trace des modèles appelés."""
    from app.speech import transcribe as speech
    from app.tutor import analysis, claude

    calls = []

    def fake_structured(db, user, *, call, model, system, prompt, schema, fast):
        calls.append({"call": call, "model": model, "prompt": prompt})
        if getattr(tutor_state, "down", False):
            raise claude.TutorUnavailable("down")
        if schema is analysis.Spots:
            return analysis.Spots(spots=[{"quote": "I have went", "hint": "Think about when."},
                                         {"quote": "not in the text", "hint": "x"}])
        return schema(
            observations=[
                {"skill_id": "g.tense.perfect", "outcome": "error", "operation": "replace", "severity": "noticeable",
                 "origin": "l1_transfer", "original": "I have went", "corrected": "I went",
                 "explanation": "Yesterday is finished: past simple.", "priority": True},
                {"skill_id": "g.tense.duration", "outcome": "error", "operation": "replace", "severity": "noticeable",
                 "origin": "l1_transfer", "original": "Since two years we work", "corrected": "For two years we have been working",
                 "explanation": "Duration: for + present perfect.", "priority": True},
                {"skill_id": "w.punctuation", "outcome": "error", "operation": "replace", "severity": "minor",
                 "origin": "unknown", "original": "office.", "corrected": "office!", "explanation": "x", "priority": False},
                {"skill_id": "l.domain", "outcome": "correct", "operation": "none", "severity": "minor",
                 "origin": "unknown", "original": "project", "corrected": "project", "explanation": "", "priority": False},
            ],
            natural_version="Yesterday I went to the office. We've been working on this project for two years.",
            pronunciation=[{"word": "office", "skill_id": "p.word_stress", "tip": "Stress the first syllable."}],
            positives=["Clear time markers."],
            cards=[
                {"kind": "grammar", "skill_id": "g.tense.perfect", "front": "Yesterday I ___ (go) to the office.", "back": "went"},
                {"kind": "expression", "skill_id": "g.tense.duration", "front": "Depuis deux ans", "back": "for two years"},
            ],
            cefr_estimate="B1",
        )

    class State:
        pass

    tutor_state = State()
    monkeypatch.setattr(claude, "structured", fake_structured)
    monkeypatch.setattr(
        speech, "transcribe",
        lambda path: {"text": TEXT, "words": [{"w": w, "start": i * 0.4, "end": i * 0.4 + 0.3, "p": 0.4 if w == "office." else 0.95}
                                              for i, w in enumerate(TEXT.split())],
                      "metrics": {"duration_s": 8.0, "words": 15, "wpm": 120, "fillers": 0, "long_pauses": 0}},
    )
    tutor_state.calls = calls
    return tutor_state


def setup_user(client, email=None, admin=None):
    if email is None:
        session = login_admin(client)
    else:
        r = client.post(f"{API}/admin/users", json={"email": email}, headers=auth(admin))
        session = client.post(f"{API}/auth/invite/accept", json={"token": token_from_link(r.json()["invite_link"], "invite")}).json()
    client.patch(f"{API}/me/settings", json={"explanation_lang": "fr", "accent": "uk", "themes": ["tech"]}, headers=auth(session))
    return session


def test_tell_session_voice_flow(client, tutor):
    me = setup_user(client)
    s = client.post(f"{API}/sessions", json={"kind": "tell"}, headers=auth(me)).json()
    assert s["theme"] == "tech" and s["topic"]["title"] and len(s["topic"]["expressions"]) == 3

    r = client.post(f"{API}/sessions/{s['id']}/turns/audio", files={"audio": ("rec.m4a", b"fake", "audio/mp4")}, headers=auth(me))
    assert r.status_code == 200, r.text
    turn = r.json()
    assert turn["text"] == TEXT and turn["unclear_words"] == ["office"]

    spots = client.post(f"{API}/turns/{turn['id']}/spots", headers=auth(me)).json()
    assert spots["spots"] == [{"span": [10, 21], "quote": "I have went", "hint": "Think about when."}]

    full = client.post(f"{API}/turns/{turn['id']}/analysis", headers=auth(me)).json()
    assert [c["corrected"] for c in full["corrections"]] == ["I went", "For two years we have been working"]
    assert full["corrections"][0]["skill"] == "Present perfect ou prétérit"  # libellé dans la langue choisie
    assert full["corrections"][0]["span"] == [10, 21]
    assert full["details"] == []  # la ponctuation n'est jamais notée à l'oral
    assert full["pronunciation"][0]["word"] == "office"
    assert full["cards_created"] == 2 and full["economy"] is False
    analysis_calls = [c for c in tutor.calls if c["call"] == "analysis"]
    assert analysis_calls[0]["model"] == "claude-opus-5-5"
    assert "office" in analysis_calls[0]["prompt"]  # candidats prononciation transmis
    assert "admin@example.com" not in analysis_calls[0]["prompt"]  # jamais l'e-mail

    # deuxième appel : résultat gardé, pas de nouvel appel à Claude
    n = len(tutor.calls)
    assert client.post(f"{API}/turns/{turn['id']}/analysis", headers=auth(me)).json() == full
    assert len(tutor.calls) == n

    assert client.post(f"{API}/observations/{full['corrections'][0]['id']}/contest", headers=auth(me)).status_code == 204

    due = client.get(f"{API}/reviews/due", headers=auth(me)).json()
    assert due["total"] == 2
    card = due["cards"][0]
    reviewed = client.post(f"{API}/reviews/{card['id']}", json={"rating": 3}, headers=auth(me)).json()
    assert reviewed["due"] > card["due"] and reviewed["reps"] == 1
    assert client.get(f"{API}/today", headers=auth(me)).json()["cards_due"] == 1

    end = client.post(f"{API}/sessions/{s['id']}/end", headers=auth(me)).json()
    assert end["turns"] == 1 and end["cards_created"] == 2 and end["attempts"][0]["priority_errors"] == 2

    export = client.get(f"{API}/me/export", headers=auth(me)).json()
    assert len(export["cards"]) == 2 and export["turns"][0]["text"] == TEXT


def test_written_turn_keeps_punctuation_and_skips_pronunciation(client, tutor):
    me = setup_user(client)
    s = client.post(f"{API}/sessions", json={}, headers=auth(me)).json()
    turn = client.post(f"{API}/sessions/{s['id']}/turns/text", json={"text": TEXT}, headers=auth(me)).json()
    full = client.post(f"{API}/turns/{turn['id']}/analysis", headers=auth(me)).json()
    assert [d["skill_id"] for d in full["details"]] == ["w.punctuation"]
    assert full["pronunciation"] == []


def test_sessions_cards_are_private(client, tutor):
    me = setup_user(client)
    s = client.post(f"{API}/sessions", json={}, headers=auth(me)).json()
    turn = client.post(f"{API}/sessions/{s['id']}/turns/text", json={"text": TEXT}, headers=auth(me)).json()
    full = client.post(f"{API}/turns/{turn['id']}/analysis", headers=auth(me)).json()
    card = client.get(f"{API}/reviews/due", headers=auth(me)).json()["cards"][0]

    other = setup_user(client, "bob@example.com", admin=me)
    h = auth(other)
    assert client.get(f"{API}/sessions/{s['id']}", headers=h).status_code == 404
    assert client.post(f"{API}/sessions/{s['id']}/turns/text", json={"text": "hi"}, headers=h).status_code == 404
    assert client.post(f"{API}/turns/{turn['id']}/analysis", headers=h).status_code == 404
    assert client.post(f"{API}/turns/{turn['id']}/spots", headers=h).status_code == 404
    assert client.post(f"{API}/observations/{full['corrections'][0]['id']}/contest", headers=h).status_code == 404
    assert client.post(f"{API}/reviews/{card['id']}", json={"rating": 3}, headers=h).status_code == 404
    assert client.delete(f"{API}/cards/{card['id']}", headers=h).status_code == 404
    assert client.get(f"{API}/reviews/due", headers=h).json()["total"] == 0


def test_economy_mode_over_budget(client, tutor):
    from app.data import db as database
    from app.data.models import Usage, User
    from sqlalchemy import select

    me = setup_user(client)
    with next(database.get_db()) as db:
        uid = db.scalar(select(User.id).where(User.email == "admin@example.com"))
        db.add(Usage(user_id=uid, call="analysis", model="claude-opus-5-5", cost_usd=5.5))
        db.commit()
    s = client.post(f"{API}/sessions", json={}, headers=auth(me)).json()
    turn = client.post(f"{API}/sessions/{s['id']}/turns/text", json={"text": TEXT}, headers=auth(me)).json()
    full = client.post(f"{API}/turns/{turn['id']}/analysis", headers=auth(me)).json()
    assert full["economy"] is True
    assert tutor.calls[-1]["model"] == "claude-haiku-5-5"
    users = client.get(f"{API}/admin/users", headers=auth(me)).json()
    assert users[0]["month_cost_usd"]["spent"] == 5.5


def test_tutor_unavailable_gives_503(client, tutor):
    me = setup_user(client)
    tutor.down = True
    s = client.post(f"{API}/sessions", json={}, headers=auth(me)).json()
    turn = client.post(f"{API}/sessions/{s['id']}/turns/text", json={"text": TEXT}, headers=auth(me)).json()
    r = client.post(f"{API}/turns/{turn['id']}/analysis", headers=auth(me))
    assert r.status_code == 503 and r.json()["code"] == "tutor_unavailable"


def test_cost_computation():
    from types import SimpleNamespace

    from app.tutor.claude import cost

    u = SimpleNamespace(input_tokens=1_000_000, output_tokens=100_000, cache_read_input_tokens=0, cache_creation_input_tokens=0)
    assert cost("claude-opus-5-5", u) == pytest.approx(6.0)
    assert cost("claude-haiku-5-5", u) == pytest.approx(0.15)


def test_fluency_metrics():
    from app.speech.transcribe import low_confidence, metrics

    words = [{"w": "So,", "start": 0, "end": 0.5, "p": 0.9}, {"w": "um", "start": 0.6, "end": 0.8, "p": 0.9},
             {"w": "three", "start": 2.5, "end": 3, "p": 0.3}] + [
             {"w": "word", "start": 3 + i, "end": 3.5 + i, "p": 0.9} for i in range(10)]
    m = metrics(words, 14)
    assert m["fillers"] == 1 and m["long_pauses"] == 1 and m["words"] == 12
    assert low_confidence(words) == ["three"]


def test_missing_credentials_give_503_not_500(client, monkeypatch):
    from types import SimpleNamespace

    from app.tutor import claude

    def no_auth(**kwargs):
        raise TypeError("Could not resolve authentication method.")

    monkeypatch.setattr(claude, "client", lambda: SimpleNamespace(messages=SimpleNamespace(parse=no_auth)))
    me = setup_user(client)
    s = client.post(f"{API}/sessions", json={}, headers=auth(me)).json()
    turn = client.post(f"{API}/sessions/{s['id']}/turns/text", json={"text": TEXT}, headers=auth(me)).json()
    assert client.post(f"{API}/turns/{turn['id']}/spots", headers=auth(me)).status_code == 503
    assert client.post(f"{API}/turns/{turn['id']}/analysis", headers=auth(me)).status_code == 503


def test_client_goes_through_company_proxy(tmp_path, monkeypatch):
    from app.config import Settings, get_settings
    from app.tutor import claude

    env = tmp_path / ".env"

    def configure(base_url):
        env.write_text(
            "ADMIN_EMAIL=admin@example.com\nJWT_SECRET=" + "x" * 48 + f"\nANTHROPIC_BASE_URL={base_url}\n"
            "ANTHROPIC_AUTH_TOKEN=proxy-token\nANTHROPIC_API_KEY=ignored-when-token\n"
            "ANTHROPIC_EXTRA_HEADERS=X-Team: english; X-Cost-Center: 42\n"
        )
        get_settings.cache_clear()
        claude.client.cache_clear()

    monkeypatch.setitem(Settings.model_config, "env_file", str(env))
    try:
        configure("https://llm-proxy.example.com/anthropic/")
        opts = claude.client_options()
        assert opts["base_url"] == "https://llm-proxy.example.com/anthropic"
        assert opts["auth_token"] == "proxy-token" and "api_key" not in opts
        assert opts["default_headers"] == {"X-Team": "english", "X-Cost-Center": "42"}
        assert str(claude.client().base_url).startswith("https://llm-proxy.example.com/anthropic")
        # une adresse qui finit par /v1 ne donne pas /v1/v1/messages
        configure("https://llm-proxy.example.com/anthropic/v1/")
        assert claude.client_options()["base_url"] == "https://llm-proxy.example.com/anthropic"
        # un jeton de proxy sans adresse de proxy n'est jamais envoyé
        configure("")
        with pytest.raises(claude.TutorUnavailable):
            claude.client_options()
        # un proxy qui renomme les modèles garde le bon tarif
        assert claude.prices("anthropic/claude-haiku-5-5") == claude.PRICES["claude-haiku-5-5"]
    finally:
        get_settings.cache_clear()
        claude.client.cache_clear()


def test_claude_settings_only_from_env_file_but_others_from_environment(tmp_path, monkeypatch):
    from app.config import Settings

    env = tmp_path / ".env"
    env.write_text("ADMIN_EMAIL=a@example.com\nJWT_SECRET=" + "x" * 40 + "\nANTHROPIC_BASE_URL=https://proxy.example.com\n"
                   "DATABASE_URL=sqlite:///./data/app.db\n")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "from-shell")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./data/test-ui.db")
    s = Settings(_env_file=str(env))
    assert s.anthropic_base_url == "https://proxy.example.com"
    assert s.anthropic_auth_token == ""  # jamais repris de l'environnement
    assert s.database_url == "sqlite:///./data/test-ui.db"  # le reste : l'environnement passe avant
