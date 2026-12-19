from conftest import ADMIN, auth, login_admin, token_from_link

API = "/api/v1"


def invite_user(c, admin_session, email="ana@example.com"):
    r = c.post(f"{API}/admin/users", json={"email": email, "first_name": "Ana"}, headers=auth(admin_session))
    assert r.status_code == 201, r.text
    return r.json()


def test_admin_created_and_activated_by_invite(client):
    s = login_admin(client)
    assert s["user"]["email"] == ADMIN
    assert s["user"]["role"] == "admin"
    assert len(s["password"]) == 20
    # le mot de passe affiché permet de se connecter
    r = client.post(f"{API}/auth/login", json={"email": ADMIN, "password": s["password"]})
    assert r.status_code == 200


def test_invite_flow_sends_mail_and_is_single_use(client):
    admin = login_admin(client)
    created = invite_user(client, admin)
    assert client.sent and client.sent[-1]["to"] == "ana@example.com"
    assert created["invite_link"] in client.sent[-1]["body"]
    assert created["invite_link"].startswith("https://client.test/app/#invite=")

    tok = token_from_link(created["invite_link"], "invite")
    r = client.post(f"{API}/auth/invite/accept", json={"token": tok})
    assert r.status_code == 200
    assert r.json()["user"]["role"] == "user"
    again = client.post(f"{API}/auth/invite/accept", json={"token": tok})
    assert again.status_code == 400
    assert again.json()["code"] == "used_link"


def test_reinvite_invalidates_previous_link(client):
    admin = login_admin(client)
    created = invite_user(client, admin)
    old = token_from_link(created["invite_link"], "invite")
    r = client.post(f"{API}/admin/users/{created['user']['id']}/invite", headers=auth(admin))
    new = token_from_link(r.json()["invite_link"], "invite")
    assert client.post(f"{API}/auth/invite/accept", json={"token": old}).status_code == 400
    assert client.post(f"{API}/auth/invite/accept", json={"token": new}).status_code == 200


def test_login_rate_limited(client):
    login_admin(client)
    for _ in range(5):
        r = client.post(f"{API}/auth/login", json={"email": ADMIN, "password": "wrong"})
        assert r.status_code == 401
    r = client.post(f"{API}/auth/login", json={"email": ADMIN, "password": "wrong"})
    assert r.status_code == 429


def test_unknown_email_same_answer(client):
    r = client.post(f"{API}/auth/login", json={"email": "nobody@example.com", "password": "x"})
    assert r.status_code == 401
    assert r.json()["code"] == "bad_credentials"
    r = client.post(f"{API}/auth/reset/request", json={"email": "nobody@example.com"})
    assert r.status_code == 202
    assert client.sent == []


def test_reset_gives_new_password_and_closes_sessions(client):
    s = login_admin(client)
    r = client.post(f"{API}/auth/reset/request", json={"email": ADMIN})
    assert r.status_code == 202
    link = client.sent[-1]["body"].split("\n")
    link = next(line for line in link if "#reset=" in line).strip()
    r = client.post(f"{API}/auth/reset/confirm", json={"token": token_from_link(link, "reset")})
    assert r.status_code == 200
    new_pwd = r.json()["password"]
    assert new_pwd != s["password"]
    assert client.post(f"{API}/auth/login", json={"email": ADMIN, "password": s["password"]}).status_code == 401
    assert client.post(f"{API}/auth/login", json={"email": ADMIN, "password": new_pwd}).status_code == 200
    # l'ancienne session ne peut plus être renouvelée
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": s["refresh_token"]}).status_code == 400


def test_refresh_rotation_and_reuse_detection(client):
    s = login_admin(client)
    r1 = client.post(f"{API}/auth/refresh", json={"refresh_token": s["refresh_token"]})
    assert r1.status_code == 200
    new_refresh = r1.json()["refresh_token"]
    # réutiliser l'ancien jeton ferme toutes les sessions, y compris la nouvelle
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": s["refresh_token"]}).status_code == 400
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": new_refresh}).status_code == 400


def test_non_admin_cannot_use_admin_routes(client):
    admin = login_admin(client)
    created = invite_user(client, admin)
    user = client.post(
        f"{API}/auth/invite/accept", json={"token": token_from_link(created["invite_link"], "invite")}
    ).json()
    assert client.get(f"{API}/admin/users", headers=auth(user)).status_code == 403
    assert client.get(f"{API}/admin/users", headers=auth(admin)).status_code == 200


def test_disabled_user_cannot_login_or_refresh(client):
    admin = login_admin(client)
    created = invite_user(client, admin)
    user = client.post(
        f"{API}/auth/invite/accept", json={"token": token_from_link(created["invite_link"], "invite")}
    ).json()
    uid = created["user"]["id"]
    assert client.post(f"{API}/admin/users/{uid}/disable", headers=auth(admin)).status_code == 200
    assert client.post(f"{API}/auth/login", json={"email": "ana@example.com", "password": user["password"]}).status_code == 403
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": user["refresh_token"]}).status_code == 400
    assert client.get(f"{API}/me", headers=auth(user)).status_code == 401


def test_settings_onboarding_and_isolation(client):
    admin = login_admin(client)
    me = client.get(f"{API}/me", headers=auth(admin)).json()
    assert me["settings"]["explanation_lang"] is None
    assert me["settings"]["onboarding_done"] is False
    r = client.patch(
        f"{API}/me/settings",
        json={"explanation_lang": "en", "accent": "uk", "themes": ["tech", "work"], "voice_rate": 1.3},
        headers=auth(admin),
    )
    assert r.status_code == 200
    assert r.json()["onboarding_done"] is True
    assert client.patch(f"{API}/me/settings", json={"voice_rate": 3}, headers=auth(admin)).status_code == 422
    # un autre utilisateur a ses propres réglages, vierges
    created = invite_user(client, admin)
    user = client.post(
        f"{API}/auth/invite/accept", json={"token": token_from_link(created["invite_link"], "invite")}
    ).json()
    other = client.get(f"{API}/me", headers=auth(user)).json()
    assert other["settings"]["explanation_lang"] is None
    assert other["settings"]["voice_rate"] == 1.0


def test_admin_cannot_delete_self_user_can(client):
    admin = login_admin(client)
    assert client.delete(f"{API}/me", headers=auth(admin)).status_code == 409
    created = invite_user(client, admin)
    user = client.post(
        f"{API}/auth/invite/accept", json={"token": token_from_link(created["invite_link"], "invite")}
    ).json()
    assert client.delete(f"{API}/me", headers=auth(user)).status_code == 204
    emails = [u["email"] for u in client.get(f"{API}/admin/users", headers=auth(admin)).json()]
    assert "ana@example.com" not in emails


def test_passkey_options_and_bad_credential(client):
    admin = login_admin(client)
    page = {"Origin": "https://client.test"}
    r = client.post(f"{API}/auth/passkey/register/options", headers=auth(admin) | page)
    assert r.status_code == 200
    opts = r.json()["options"]
    assert opts["rp"]["id"] == "client.test"
    assert opts["authenticatorSelection"]["residentKey"] == "required"
    bad = client.post(
        f"{API}/auth/passkey/register/verify",
        json={"challenge_id": r.json()["challenge_id"], "credential": {"id": "x", "rawId": "x", "response": {}, "type": "public-key"}},
        headers=auth(admin) | page,
    )
    assert bad.status_code == 400
    # le défi est à usage unique
    again = client.post(
        f"{API}/auth/passkey/register/verify",
        json={"challenge_id": r.json()["challenge_id"], "credential": {}},
        headers=auth(admin) | page,
    )
    assert again.status_code == 400
    login_opts = client.post(f"{API}/auth/passkey/login/options", headers=page).json()
    assert login_opts["options"]["rpId"] == "client.test"


def test_passkey_site_follows_page_and_rejects_unknown_pages(client):
    local = client.post(f"{API}/auth/passkey/login/options", headers={"Origin": "http://localhost:5173"})
    assert local.json()["options"]["rpId"] == "localhost"
    assert client.post(f"{API}/auth/passkey/login/options", headers={"Origin": "https://evil.test"}).status_code == 400
    assert client.post(f"{API}/auth/passkey/login/options").status_code == 400


def test_cors_only_for_client_origin(client):
    ok = client.options(
        f"{API}/auth/login",
        headers={"Origin": "https://client.test", "Access-Control-Request-Method": "POST"},
    )
    assert ok.headers.get("access-control-allow-origin") == "https://client.test"
    ko = client.options(
        f"{API}/auth/login",
        headers={"Origin": "https://evil.test", "Access-Control-Request-Method": "POST"},
    )
    assert ko.headers.get("access-control-allow-origin") is None


def test_links_carry_server_address_when_configured(client, monkeypatch):
    from app.config import get_settings

    admin = login_admin(client)
    monkeypatch.setenv("SERVER_PUBLIC_URL", "https://mac.tailnet.ts.net/")
    get_settings.cache_clear()
    r = client.post(f"{API}/admin/users", json={"email": "bob@example.com"}, headers=auth(admin))
    assert r.json()["invite_link"].endswith("&server=https%3A%2F%2Fmac.tailnet.ts.net")


def test_private_network_preflight(client):
    pre = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Private-Network": "true"}
    ok = client.options(f"{API}/auth/login", headers=pre | {"Origin": "https://client.test"})
    assert ok.status_code == 200
    assert ok.headers.get("access-control-allow-private-network") == "true"
    # une page inconnue est refusée : pas d'origine autorisée, donc le navigateur bloque
    bad = client.options(f"{API}/auth/login", headers=pre | {"Origin": "https://evil.test"})
    assert bad.status_code == 400
    assert "access-control-allow-origin" not in bad.headers
