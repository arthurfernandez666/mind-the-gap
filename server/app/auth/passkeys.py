"""Passkeys (WebAuthn) : connexion par Face ID, Touch ID ou empreinte."""

import json
from urllib.parse import urlparse
from datetime import timedelta

import webauthn
from sqlalchemy import select
from sqlalchemy.orm import Session
from webauthn.helpers import bytes_to_base64url
from webauthn.helpers.exceptions import WebAuthnException

# Toute réponse mal formée ou invalide renvoyée par le navigateur
_BAD_RESPONSE = (WebAuthnException, ValueError, TypeError, KeyError)
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.auth import security
from app.auth.service import AuthError, SessionTokens, start_session
from app.config import get_settings
from app.data.models import Passkey, User, WebAuthnChallenge

CHALLENGE_LIFETIME = timedelta(minutes=5)


def site_for(origin: str | None) -> tuple[str, str]:
    """Origine de la page qui fait la demande -> (origine attendue, identifiant de site WebAuthn)."""
    origin = (origin or "").rstrip("/")
    if origin not in get_settings().allowed_origins:
        raise AuthError("passkey_failed", "Page non autorisée pour les passkeys.", 400)
    host = urlparse(origin).hostname or ""
    return origin, host


def _store_challenge(db: Session, kind: str, challenge: bytes, user: User | None) -> str:
    ch = WebAuthnChallenge(
        kind=kind, challenge=challenge, user_id=user.id if user else None,
        expires_at=security.utcnow() + CHALLENGE_LIFETIME,
    )
    db.add(ch)
    db.commit()
    return ch.id


def _pop_challenge(db: Session, challenge_id: str, kind: str) -> WebAuthnChallenge:
    ch = db.get(WebAuthnChallenge, challenge_id)
    if ch is None or ch.kind != kind:
        raise AuthError("passkey_failed", "Demande expirée, réessaie.", 400)
    db.delete(ch)
    db.flush()
    if security.aware(ch.expires_at) < security.utcnow():
        db.commit()
        raise AuthError("passkey_failed", "Demande expirée, réessaie.", 400)
    return ch


def registration_options(db: Session, user: User, origin: str | None) -> dict:
    s = get_settings()
    _, rp_id = site_for(origin)
    options = webauthn.generate_registration_options(
        rp_id=rp_id,
        rp_name=s.rp_name,
        user_name=user.email,
        user_id=user.id.encode(),
        user_display_name=user.first_name or user.email,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=p.credential_id) for p in user.passkeys],
    )
    challenge_id = _store_challenge(db, "register", options.challenge, user)
    return {"challenge_id": challenge_id, "options": json.loads(webauthn.options_to_json(options))}


def verify_registration(db: Session, user: User, challenge_id: str, credential: dict, name: str, origin: str | None) -> Passkey:
    expected_origin, rp_id = site_for(origin)
    ch = _pop_challenge(db, challenge_id, "register")
    if ch.user_id != user.id:
        raise AuthError("passkey_failed", "Demande invalide.", 400)
    try:
        verified = webauthn.verify_registration_response(
            credential=credential,
            expected_challenge=ch.challenge,
            expected_rp_id=rp_id,
            expected_origin=expected_origin,
            require_user_verification=True,
        )
    except _BAD_RESPONSE as exc:
        db.commit()
        raise AuthError("passkey_failed", "La passkey n'a pas pu être enregistrée.", 400) from exc
    pk = Passkey(
        user_id=user.id,
        credential_id=verified.credential_id,
        public_key=verified.credential_public_key,
        sign_count=verified.sign_count,
        transports=credential.get("response", {}).get("transports", []) or [],
        name=(name or "Appareil")[:100],
    )
    db.add(pk)
    db.commit()
    return pk


def authentication_options(db: Session, origin: str | None) -> dict:
    _, rp_id = site_for(origin)
    # Pas de liste de clés : le navigateur propose les passkeys du site (clés « découvrables »)
    options = webauthn.generate_authentication_options(
        rp_id=rp_id, user_verification=UserVerificationRequirement.REQUIRED
    )
    challenge_id = _store_challenge(db, "login", options.challenge, None)
    return {"challenge_id": challenge_id, "options": json.loads(webauthn.options_to_json(options))}


def verify_authentication(db: Session, challenge_id: str, credential: dict, origin: str | None) -> tuple[User, SessionTokens]:
    expected_origin, rp_id = site_for(origin)
    ch = _pop_challenge(db, challenge_id, "login")
    try:
        raw_id = webauthn.base64url_to_bytes(credential.get("rawId") or credential.get("id", ""))
    except _BAD_RESPONSE as exc:
        db.commit()
        raise AuthError("passkey_failed", "La connexion par passkey a échoué.", 401) from exc
    pk = db.scalar(select(Passkey).where(Passkey.credential_id == raw_id))
    if pk is None:
        db.commit()
        raise AuthError("passkey_unknown", "Passkey inconnue : connecte-toi avec ton mot de passe.", 401)
    try:
        verified = webauthn.verify_authentication_response(
            credential=credential,
            expected_challenge=ch.challenge,
            expected_rp_id=rp_id,
            expected_origin=expected_origin,
            credential_public_key=pk.public_key,
            credential_current_sign_count=pk.sign_count,
            require_user_verification=True,
        )
    except _BAD_RESPONSE as exc:
        db.commit()
        raise AuthError("passkey_failed", "La connexion par passkey a échoué.", 401) from exc
    user = pk.user
    if user.status != "active":
        db.commit()
        raise AuthError("account_disabled", "Ce compte est désactivé.", 403)
    pk.sign_count = verified.new_sign_count
    pk.last_used_at = security.utcnow()
    tokens = start_session(db, user)
    db.commit()
    return user, tokens


def public_view(pk: Passkey) -> dict:
    return {
        "id": pk.id,
        "name": pk.name,
        "created_at": pk.created_at.isoformat(),
        "last_used_at": pk.last_used_at.isoformat() if pk.last_used_at else None,
        "credential": bytes_to_base64url(pk.credential_id)[:8],
    }
