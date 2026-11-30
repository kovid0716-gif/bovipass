"""Генерация docs/DB_SCHEMA.md из моделей SQLAlchemy: `python -m app.schema_doc`.

Документ строится из кода, поэтому схема в репозитории всегда совпадает с моделями.
Описания таблиц берутся из докстрингов классов, описания полей — из словаря FIELD_NOTES.
"""
from __future__ import annotations

import inspect
from pathlib import Path

from sqlalchemy import Boolean, Date, DateTime, Float, Integer, String, Text

from . import models as m
from .config import PROJECT_DIR
from .db import Base

TABLE_TITLES = {
    "animals": "Животное — паспорт. Идентификатор жизни — ИНЖ",
    "inv_assignments": "История инвентарных номеров (номер переиспользуется после выбытия)",
    "bulls": "Справочник быков-производителей",
    "inseminations": "Осеменения и результаты УЗИ",
    "calvings": "Отёлы и телята",
    "milk_tests": "Контрольные дойки",
    "treatments": "Ветжурнал: лечение и сроки ожидания по молоку",
    "vet_procedures": "Плановые вакцинации и исследования",
    "movements": "Переводы между группами",
    "disposals": "Выбытие: продажа, выбраковка, гибель",
    "users": "Пользователи и роли",
    "audit_log": "Журнал изменений: кто, когда, что внёс",
    "usage_events": "Использование функций (открытия и оценки AI-сводки)",
    "import_runs": "Запуски переноса Excel со статистикой",
    "data_issues": "Замечания к качеству исходных данных (лист и строка Excel)",
    "match_reviews": "Очередь сверки: записи ветжурнала «только кличка»",
}

FIELD_NOTES = {
    "inj": "ИНЖ, номер ушной бирки, формат KZT + 9 цифр; уникален",
    "inv_no": "инвентарный номер (текущий или последний)",
    "dam_id": "мать (ссылка на animals)",
    "sire_id": "отец (ссылка на bulls)",
    "status": "active / sold / culled / dead / disposed / unknown",
    "source": "registry — из реестра; reconstructed — восстановлено по событиям; manual — заведено в системе",
    "valid_from": "с какой даты животное носит номер",
    "valid_to": "по какую дату (выбытие или передача номера)",
    "preg_result": "pregnant / open",
    "calf_id": "телёнок (ссылка на animals)",
    "scc": "соматические клетки, тыс./мл",
    "dim": "день лактации на дату дойки",
    "withdrawal_until": "последний день, когда молоко нельзя сдавать",
    "match_method": "inv — по номеру; evidence — по кличке и свидетельствам; manual — решение специалиста",
    "source_sheet": "лист исходного Excel",
    "source_row": "строка исходного Excel",
    "created_by_id": "кто внёс запись в системе (ссылка на users)",
    "severity": "error / warning / info",
    "candidates": "JSON: кандидаты, вероятности, объяснения",
    "status_review": "auto / pending / confirmed / rejected",
}


def _type(col) -> str:
    t = col.type
    for cls, name in ((Integer, "int"), (Float, "float"), (Boolean, "bool"), (DateTime, "datetime"),
                      (Date, "date"), (Text, "text"), (String, "string")):
        if isinstance(t, cls):
            return name
    return "json" if t.__class__.__name__ == "JSON" else t.__class__.__name__.lower()


def build() -> str:
    tables = [t for t in Base.metadata.sorted_tables]
    lines = ["# Схема базы данных BoviPass", "",
             "> Сгенерировано из моделей SQLAlchemy (`backend/app/models.py`) командой "
             "`python -m app.schema_doc` в папке `backend`. Не редактируйте вручную.", "",
             "## Связи", "", "```mermaid", "erDiagram"]
    rels = []
    for t in tables:
        for fk in t.foreign_keys:
            parent = fk.column.table.name
            card = "|o--o{" if fk.parent.nullable else "||--o{"
            rels.append(f'    {parent} {card} {t.name} : "{fk.parent.name}"')
    lines += sorted(set(rels))
    for t in tables:
        lines.append(f"    {t.name} {{")
        for c in t.columns:
            key = " PK" if c.primary_key else (" FK" if c.foreign_keys else (" UK" if c.unique else ""))
            lines.append(f"        {_type(c)} {c.name}{key}")
        lines.append("    }")
    lines += ["```", "", "## Таблицы", ""]
    docs = {cls.__tablename__: inspect.getdoc(cls) for cls in vars(m).values()
            if inspect.isclass(cls) and hasattr(cls, "__tablename__")}
    for t in tables:
        lines += [f"### `{t.name}` — {TABLE_TITLES.get(t.name, '')}", ""]
        if docs.get(t.name):
            lines += [docs[t.name].split("\n\n")[0].replace("\n", " "), ""]
        lines += ["| Поле | Тип | Ограничения | Описание |", "|---|---|---|---|"]
        for c in t.columns:
            cons = []
            if c.primary_key:
                cons.append("PK")
            for fk in c.foreign_keys:
                cons.append(f"FK → `{fk.column.table.name}.{fk.column.name}`")
            if c.unique:
                cons.append("уникально")
            if not c.nullable and not c.primary_key:
                cons.append("NOT NULL")
            note = FIELD_NOTES.get("status_review" if (t.name == "match_reviews" and c.name == "status") else c.name, "")
            lines.append(f"| `{c.name}` | {_type(c)} | {', '.join(cons)} | {note} |")
        idx = [f"`{i.name}` ({', '.join(col.name for col in i.columns)})" for i in t.indexes]
        if idx:
            lines += ["", "Индексы: " + "; ".join(sorted(idx))]
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    out = PROJECT_DIR / "docs" / "DB_SCHEMA.md"
    out.write_text(build(), encoding="utf-8")
    print(f"Схема записана: {out}")
