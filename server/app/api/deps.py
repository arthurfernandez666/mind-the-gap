"""Dépendances communes : utilisateur connecté, rôle admin."""

import jwt
from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.auth.security import decode_access_token
from app.data.db import get_db
from app.data.models import User


def current_user(authorization: str = Header(default=""), db: Session = Depends(get_db)) -> User:
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, detail={"code": "not_authenticated", "message": "Connexion requise."})
    try:
        payload = decode_access_token(token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, detail={"code": "token_expired", "message": "Session expirée."})
    except jwt.InvalidTokenError:
        raise HTTPException(401, detail={"code": "not_authenticated", "message": "Connexion requise."})
    user = db.get(User, payload["sub"])
    if user is None or user.status != "active":
        raise HTTPException(401, detail={"code": "not_authenticated", "message": "Connexion requise."})
    return user


def admin_user(user: User = Depends(current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, detail={"code": "forbidden", "message": "Réservé à l'administrateur."})
    return user
