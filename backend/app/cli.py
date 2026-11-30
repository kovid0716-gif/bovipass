"""Командная строка: `python -m app.cli init|import <файл>|users`."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from .config import settings
from .db import Base, SessionLocal, engine
from .etl.loader import run_import
from .services.users import ensure_demo_users


def cmd_init(_args) -> None:
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        if settings.demo_users:
            ensure_demo_users(s)
    print("База данных готова:", settings.database_url)


def cmd_import(args) -> None:
    Base.metadata.create_all(engine)
    path = Path(args.file or settings.seed_xlsx)
    if not path.exists():
        sys.exit(f"Файл не найден: {path}. Положите выгрузку заказчика в data/case1.xlsx или укажите путь.")
    t0 = time.perf_counter()
    with SessionLocal() as s:
        if settings.demo_users:
            ensure_demo_users(s)
        run = run_import(s, path, path.name)
        print(json.dumps(run.stats, ensure_ascii=False, indent=2))
    print(f"Готово за {time.perf_counter() - t0:.1f} с")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="bovipass")
    sub = p.add_subparsers(required=True)
    sub.add_parser("init", help="создать таблицы и демо-пользователей").set_defaults(fn=cmd_init)
    imp = sub.add_parser("import", help="перенести данные из Excel заказчика")
    imp.add_argument("file", nargs="?")
    imp.set_defaults(fn=cmd_import)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
