"""Настройки приложения. Всё берётся из переменных окружения (12-factor)."""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent  # backend/
PROJECT_DIR = BASE_DIR.parent


def _persistent_secret() -> str:
    """Секрет из SECRET_KEY или из локального файла (создаётся один раз), чтобы
    сессии и подписи выписок не сбрасывались при перезапуске."""
    env = os.environ.get("SECRET_KEY")
    if env:
        return env
    path = BASE_DIR / ".secret_key"
    try:
        if path.exists():
            return path.read_text().strip()
        key = secrets.token_urlsafe(48)
        path.write_text(key)
        return key
    except OSError:
        return secrets.token_urlsafe(48)


def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    return value if value not in (None, "") else default


@dataclass(frozen=True)
class Settings:
    database_url: str = field(
        default_factory=lambda: _env("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'bovipass.db').as_posix()}")
    )
    # Секрет подписи JWT. В пилоте ОБЯЗАТЕЛЬНО задать через окружение.
    secret_key: str = field(default_factory=_persistent_secret)
    token_ttl_minutes: int = field(default_factory=lambda: int(_env("TOKEN_TTL_MINUTES", "720")))
    # Путь к Excel-файлу заказчика для первичной загрузки.
    seed_xlsx: Path = field(
        default_factory=lambda: Path(_env("SEED_XLSX", str(PROJECT_DIR / "data" / "case1.xlsx")))
    )
    # Дата отсчёта для календаря работ. "auto" = последняя дата события в данных
    # (демо-режим: выданные данные заканчиваются октябрём 2026).
    reference_date: str = field(default_factory=lambda: _env("REFERENCE_DATE", "auto"))
    # Создавать демо-пользователей при старте (для стенда жюри).
    demo_users: bool = field(default_factory=lambda: _env("DEMO_USERS", "1") == "1")
    # AI-сводка через Claude API — включается только при наличии ключа.
    anthropic_model: str = field(default_factory=lambda: _env("ANTHROPIC_MODEL", "claude-opus-5-5"))
    # Необязательно: откуда скачать выгрузку, если файла нет (облачный демо-стенд,
    # чтобы не хранить данные заказчика в публичном репозитории).
    seed_xlsx_url: str | None = field(default_factory=lambda: _env("SEED_XLSX_URL"))
    frontend_dist: Path = field(
        default_factory=lambda: Path(_env("FRONTEND_DIST", str(PROJECT_DIR / "frontend" / "dist")))
    )

    @property
    def ai_enabled(self) -> bool:
        return bool(_env("ANTHROPIC_API_KEY") or _env("ANTHROPIC_AUTH_TOKEN"))


settings = Settings()
