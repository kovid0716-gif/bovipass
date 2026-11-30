"""BoviPass — цифровой паспорт КРС. Точка входа FastAPI."""
from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager
from datetime import date

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import models as m
from .api import animals, herd
from .config import settings
from .db import Base, SessionLocal, engine, get_session
from .etl.normalize import GROUP_ORDER, GROUPS
from .security import ADMIN, EDIT, VIEW, create_token, current_user, verify_certificate
from .services.snapshot import compute_ref_date, get_snapshot
from .services.users import DEMO_PASSWORD, DEMO_USERS, ROLE_LABELS, ensure_demo_users, verify_password

log = logging.getLogger("bovipass")


def _download_seed() -> None:
    """Скачать выгрузку по SEED_XLSX_URL (облачный демо-стенд без данных в репозитории)."""
    if not settings.seed_xlsx_url:
        return
    import urllib.request

    try:
        settings.seed_xlsx.parent.mkdir(parents=True, exist_ok=True)
        tmp = settings.seed_xlsx.with_suffix(".part")
        with urllib.request.urlopen(settings.seed_xlsx_url, timeout=120) as r, open(tmp, "wb") as f:
            f.write(r.read())
        if tmp.read_bytes()[:2] != b"PK":  # xlsx — это zip-архив
            tmp.unlink(missing_ok=True)
            log.error("По SEED_XLSX_URL пришёл не файл Excel — загрузка пропущена")
            return
        tmp.replace(settings.seed_xlsx)
        log.warning("Выгрузка скачана: %s", settings.seed_xlsx)
    except OSError as exc:
        log.error("Не удалось скачать выгрузку: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        if settings.demo_users:
            ensure_demo_users(s)
        if s.scalar(select(m.Animal.id).limit(1)) is None and not settings.seed_xlsx.exists():
            _download_seed()
        if s.scalar(select(m.Animal.id).limit(1)) is None and settings.seed_xlsx.exists():
            from .etl.loader import run_import

            log.warning("База пуста — первичная загрузка из %s", settings.seed_xlsx)
            run_import(s, settings.seed_xlsx, settings.seed_xlsx.name)

    def _warm() -> None:  # прогрев снимка стада, чтобы первый запрос был быстрым
        with SessionLocal() as s:
            get_snapshot(s)

    threading.Thread(target=_warm, daemon=True).start()
    yield


app = FastAPI(title="BoviPass — цифровой паспорт КРС", version="1.0.0", lifespan=lifespan)
app.include_router(animals.router)
app.include_router(herd.router)


class LoginIn(BaseModel):
    login: str
    password: str


@app.post("/api/auth/login", tags=["auth"])
def login(body: LoginIn, session: Session = Depends(get_session)):
    user = session.scalars(select(m.User).where(m.User.login == body.login.strip().lower())).first()
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Неверный логин или пароль")
    return {"token": create_token(user)}


@app.post("/api/auth/demo/{role}", tags=["auth"])
def demo_login(role: str, session: Session = Depends(get_session)):
    """Переключатель ролей демо-стенда: вход без пароля, по названию роли.

    Работает только при DEMO_USERS=1 (стенд для жюри). На пилоте режим выключен,
    и вход идёт по логину и паролю через /api/auth/login.
    """
    if not settings.demo_users:
        raise HTTPException(404, "Демо-режим выключен")
    login_name = next((login for login, _name, r in DEMO_USERS if r == role), None)
    user = session.scalars(select(m.User).where(m.User.login == login_name)).first() if login_name else None
    if user is None or not user.is_active:
        raise HTTPException(404, "Неизвестная роль")
    return {"token": create_token(user)}


@app.get("/api/meta", tags=["auth"])
def meta(user: m.User = Depends(current_user), session: Session = Depends(get_session)):
    bulls = session.scalars(select(m.Bull).order_by(m.Bull.name)).all()
    ref = compute_ref_date(session)
    return {
        "user": {"id": user.id, "login": user.login, "full_name": user.full_name, "role": user.role,
                 "role_label": ROLE_LABELS[user.role]},
        "view": sorted(VIEW[user.role]),
        "edit": sorted(EDIT[user.role]),
        "admin": sorted(ADMIN[user.role]),
        "groups": [{"name": g, "category": GROUPS[g]} for g in GROUP_ORDER],
        "bulls": [{"id": b.id, "code": b.code, "name": b.name, "breed": b.breed} for b in bulls],
        "ref_date": ref.isoformat(),
        "demo_ref_date": ref != date.today(),
        "ai_enabled": settings.ai_enabled,
    }


@app.get("/api/demo-accounts", tags=["auth"])
def demo_accounts():
    """Учётные записи демо-стенда (только если включён DEMO_USERS)."""
    if not settings.demo_users:
        return []
    return [{"login": login, "name": name, "role": role, "role_label": ROLE_LABELS[role], "password": DEMO_PASSWORD}
            for login, name, role in DEMO_USERS]


@app.get("/api/public/verify", tags=["public"])
def verify(inj: str, issued: str, sig: str, session: Session = Depends(get_session)):
    """Проверка подлинности выписки по QR-коду (без входа в систему, только сведения выписки)."""
    if not verify_certificate(inj, issued, sig):
        raise HTTPException(404, "Выписка не найдена или подпись неверна")
    a = session.scalars(select(m.Animal).where(m.Animal.inj == inj)).first()
    if a is None:
        raise HTTPException(404, "Животное не найдено")
    return {"valid": True, "issued": issued, "inj": a.inj, "breed": a.breed,
            "birth_date": a.birth_date.isoformat() if a.birth_date else None, "sex": a.sex,
            "status": a.status, "origin": a.origin}


@app.get("/api/health", tags=["public"])
def health():
    return {"status": "ok"}


# ---------------------------------------------------------------- фронтенд (SPA)
_dist = settings.frontend_dist
if _dist.exists():
    app.mount("/assets", StaticFiles(directory=_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        f = _dist / path
        if path and f.is_file() and f.resolve().is_relative_to(_dist.resolve()):
            return FileResponse(f)
        # index.html не кешируется: после обновления браузер сразу получит новую версию интерфейса
        return FileResponse(_dist / "index.html", headers={"Cache-Control": "no-cache"})
