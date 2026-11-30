"""Пользователи, пароли и демо-учётные записи."""
from __future__ import annotations

import hashlib
import hmac
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m

ROLE_LABELS = {
    "zootech": "Зоотехник",
    "vet": "Ветврач",
    "operator": "Оператор",
    "manager": "Руководитель",
}

# Демо-пользователи стенда. Пароль одинаковый и опубликован в README — только для демонстрации.
DEMO_PASSWORD = "demo2026"
DEMO_USERS = [
    ("zootech", "Иванова Т. (зоотехник)", "zootech"),
    ("vet", "Жумабаев Е.К. (ветврач)", "vet"),
    ("operator", "Оператор доения", "operator"),
    ("manager", "Руководитель комплекса", "manager"),
]

_ITER = 200_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), _ITER).hex()
    return f"pbkdf2_sha256${_ITER}${salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt, digest = stored.split("$")
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    calc = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iters)).hex()
    return hmac.compare_digest(calc, digest)


def ensure_demo_users(session: Session) -> None:
    existing = set(session.scalars(select(m.User.login)))
    for login, name, role in DEMO_USERS:
        if login not in existing:
            session.add(m.User(login=login, full_name=name, role=role, password_hash=hash_password(DEMO_PASSWORD)))
    session.commit()
