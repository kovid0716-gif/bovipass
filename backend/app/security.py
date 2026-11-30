"""Аутентификация (JWT) и ролевая модель доступа.

Роли из кейса: зоотехник, ветврач, оператор, руководитель. Каждая роль
видит и вносит данные в пределах своей работы — матрица ниже является
единственным источником правды и для API, и для интерфейса (/api/meta).
"""
from __future__ import annotations

import hashlib
import hmac
from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from . import models as m
from .config import settings
from .db import get_session

ROLES = ("zootech", "vet", "operator", "manager")

# Разделы паспорта, которые видит роль
VIEW: dict[str, set[str]] = {
    "zootech": {"identity", "origin", "reproduction", "calvings", "milk", "health", "movements", "disposal", "audit", "quality"},
    "vet": {"identity", "origin", "reproduction", "calvings", "milk", "health", "movements", "disposal", "audit", "quality"},
    "operator": {"identity", "calvings", "milk", "movements", "withdrawal"},
    "manager": {"identity", "origin", "reproduction", "calvings", "milk", "health", "movements", "disposal", "audit", "quality"},
}

# Какие записи роль может вносить
EDIT: dict[str, set[str]] = {
    "zootech": {"animal", "insemination", "preg_check", "calving", "movement", "disposal"},
    "vet": {"treatment", "procedure", "preg_check"},
    "operator": {"milk_test", "calving", "movement"},
    "manager": set(),
}

# Административные действия
ADMIN: dict[str, set[str]] = {
    "zootech": {"resolve_quality"},
    "vet": {"resolve_review"},
    "operator": set(),
    "manager": {"import", "resolve_review", "resolve_quality", "users"},
}

_bearer = HTTPBearer(auto_error=False)


def create_token(user: m.User) -> str:
    now = datetime.now(UTC)
    payload = {"sub": str(user.id), "role": user.role, "iat": now,
               "exp": now + timedelta(minutes=settings.token_ttl_minutes)}
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: Session = Depends(get_session),
) -> m.User:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Требуется вход в систему")
    try:
        payload = jwt.decode(creds.credentials, settings.secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Сессия истекла, войдите снова") from None
    user = session.get(m.User, int(payload["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Пользователь не найден")
    return user


def require_edit(user: m.User, kind: str) -> None:
    if kind not in EDIT.get(user.role, set()):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Эта запись не входит в обязанности вашей роли")


def require_admin(user: m.User, action: str) -> None:
    if action not in ADMIN.get(user.role, set()):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Недостаточно прав для этого действия")


def can_view(user: m.User, section: str) -> bool:
    return section in VIEW.get(user.role, set())


# ---------------------------------------------------------------- подпись справок для QR


def sign_certificate(inj: str, issued: str) -> str:
    msg = f"{inj}|{issued}".encode()
    return hmac.new(settings.secret_key.encode(), msg, hashlib.sha256).hexdigest()[:24]


def verify_certificate(inj: str, issued: str, sig: str) -> bool:
    return hmac.compare_digest(sign_certificate(inj, issued), sig)
