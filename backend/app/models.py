"""Модель данных BoviPass.

Ключевые решения:
* Животное идентифицируется ИНЖ (стабилен всю жизнь). Инвентарный номер — временный:
  на комплексе он переиспользуется после выбытия, поэтому хранится история назначений
  (`InvAssignment`) с периодом действия.
* Каждое событие жизни — отдельная типизированная таблица со ссылкой на животное,
  происхождением записи (лист/строка исходного файла или пользователь) и временем ввода.
* Всё, что не удалось однозначно разобрать при переносе, не теряется:
  попадает в `DataIssue` (журнал качества) или `MatchReview` (очередь сверки).
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class SourceMixin(TimestampMixin):
    """Откуда пришла запись: строка исходного Excel или ручной ввод пользователя."""

    source_sheet: Mapped[str | None] = mapped_column(String(40))
    source_row: Mapped[int | None] = mapped_column(Integer)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


# ---------------------------------------------------------------- справочники


class Bull(Base):
    __tablename__ = "bulls"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(64))
    breed: Mapped[str | None] = mapped_column(String(64))
    supplier: Mapped[str | None] = mapped_column(String(64))
    country: Mapped[str | None] = mapped_column(String(64))


# ---------------------------------------------------------------- животное


class Animal(TimestampMixin, Base):
    __tablename__ = "animals"

    id: Mapped[int] = mapped_column(primary_key=True)
    inj: Mapped[str | None] = mapped_column(String(16), unique=True, index=True)
    inv_no: Mapped[int | None] = mapped_column(Integer, index=True)  # текущий / последний
    name: Mapped[str | None] = mapped_column(String(64), index=True)
    sex: Mapped[str] = mapped_column(String(1))  # F / M
    breed: Mapped[str | None] = mapped_column(String(64))
    birth_date: Mapped[date | None] = mapped_column(Date)
    dam_id: Mapped[int | None] = mapped_column(ForeignKey("animals.id"))
    dam_raw: Mapped[str | None] = mapped_column(String(64))
    sire_id: Mapped[int | None] = mapped_column(ForeignKey("bulls.id"))
    sire_raw: Mapped[str | None] = mapped_column(String(64))
    origin: Mapped[str | None] = mapped_column(String(64))
    origin_country_no: Mapped[str | None] = mapped_column(String(32))
    arrival_date: Mapped[date | None] = mapped_column(Date)
    group: Mapped[str | None] = mapped_column(String(48), index=True)
    status: Mapped[str] = mapped_column(String(16), index=True, default="active")
    exit_date: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(Text)
    # registry — из реестра; reconstructed — восстановлено по событиям; manual — заведено в системе
    source: Mapped[str] = mapped_column(String(16), default="registry")
    source_row: Mapped[int | None] = mapped_column(Integer)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, onupdate=func.now())

    sire: Mapped[Bull | None] = relationship(lazy="joined")
    dam: Mapped[Animal | None] = relationship(remote_side="Animal.id", lazy="select")


class InvAssignment(Base):
    """Период, в течение которого животное носило инвентарный номер."""

    __tablename__ = "inv_assignments"
    __table_args__ = (Index("ix_inv_assign_no", "inv_no", "valid_from"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    animal_id: Mapped[int] = mapped_column(ForeignKey("animals.id", ondelete="CASCADE"))
    inv_no: Mapped[int] = mapped_column(Integer)
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)


# ---------------------------------------------------------------- события


def _event_index(table: str) -> Index:
    return Index(f"ix_{table}_animal_date", "animal_id", "date")


class Insemination(SourceMixin, Base):
    __tablename__ = "inseminations"
    __table_args__ = (_event_index("inseminations"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    animal_id: Mapped[int] = mapped_column(ForeignKey("animals.id", ondelete="CASCADE"))
    date: Mapped[date] = mapped_column(Date)
    bull_id: Mapped[int | None] = mapped_column(ForeignKey("bulls.id"))
    bull_raw: Mapped[str | None] = mapped_column(String(64))
    sexed_semen: Mapped[bool] = mapped_column(Boolean, default=False)
    technician: Mapped[str | None] = mapped_column(String(64))
    heat_detection: Mapped[str | None] = mapped_column(String(32))
    preg_check_date: Mapped[date | None] = mapped_column(Date)
    preg_result: Mapped[str | None] = mapped_column(String(16))  # pregnant / open

    bull: Mapped[Bull | None] = relationship(lazy="joined")


class Calving(SourceMixin, Base):
    __tablename__ = "calvings"
    __table_args__ = (_event_index("calvings"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    animal_id: Mapped[int] = mapped_column(ForeignKey("animals.id", ondelete="CASCADE"))
    date: Mapped[date] = mapped_column(Date)
    lactation_no: Mapped[int | None] = mapped_column(Integer)
    ease: Mapped[str | None] = mapped_column(String(16))  # easy / assisted / difficult
    calf_sex: Mapped[str | None] = mapped_column(String(1))
    calf_weight: Mapped[float | None] = mapped_column(Float)
    calf_inv: Mapped[int | None] = mapped_column(Integer)
    calf_id: Mapped[int | None] = mapped_column(ForeignKey("animals.id"))
    twins: Mapped[bool] = mapped_column(Boolean, default=False)
    calf_died: Mapped[bool] = mapped_column(Boolean, default=False)
    retained_placenta: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str | None] = mapped_column(String(128))


class MilkTest(SourceMixin, Base):
    __tablename__ = "milk_tests"
    __table_args__ = (_event_index("milk_tests"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    animal_id: Mapped[int] = mapped_column(ForeignKey("animals.id", ondelete="CASCADE"))
    date: Mapped[date] = mapped_column(Date)
    milk_kg: Mapped[float | None] = mapped_column(Float)
    fat_pct: Mapped[float | None] = mapped_column(Float)
    protein_pct: Mapped[float | None] = mapped_column(Float)
    scc: Mapped[float | None] = mapped_column(Float)  # тыс./мл
    dim: Mapped[int | None] = mapped_column(Integer)
    lactation_no: Mapped[int | None] = mapped_column(Integer)


class Treatment(SourceMixin, Base):
    __tablename__ = "treatments"
    __table_args__ = (_event_index("treatments"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    # Может быть пустым, пока запись ждёт сверки (см. MatchReview)
    animal_id: Mapped[int | None] = mapped_column(ForeignKey("animals.id", ondelete="CASCADE"))
    animal_ref_raw: Mapped[str | None] = mapped_column(String(64))
    date: Mapped[date] = mapped_column(Date)
    diagnosis: Mapped[str] = mapped_column(String(64))
    diagnosis_raw: Mapped[str | None] = mapped_column(String(128))
    drug: Mapped[str | None] = mapped_column(String(64))
    dose: Mapped[str | None] = mapped_column(String(64))
    route: Mapped[str | None] = mapped_column(String(32))
    course_days: Mapped[int | None] = mapped_column(Integer)
    milk_withdrawal_days: Mapped[int] = mapped_column(Integer, default=0)
    # Последний день, когда молоко нельзя сдавать (включительно)
    withdrawal_until: Mapped[date | None] = mapped_column(Date, index=True)
    vet: Mapped[str | None] = mapped_column(String(64))
    match_method: Mapped[str | None] = mapped_column(String(24))
    match_confidence: Mapped[float | None] = mapped_column(Float)


class VetProcedure(SourceMixin, Base):
    __tablename__ = "vet_procedures"
    __table_args__ = (_event_index("vet_procedures"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    animal_id: Mapped[int] = mapped_column(ForeignKey("animals.id", ondelete="CASCADE"))
    date: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(24))  # код мероприятия
    title: Mapped[str] = mapped_column(String(96))
    is_test: Mapped[bool] = mapped_column(Boolean, default=False)
    drug: Mapped[str | None] = mapped_column(String(96))
    batch: Mapped[str | None] = mapped_column(String(24))
    result: Mapped[str | None] = mapped_column(String(16))  # negative / positive
    result_raw: Mapped[str | None] = mapped_column(String(32))


class Movement(SourceMixin, Base):
    __tablename__ = "movements"
    __table_args__ = (_event_index("movements"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    animal_id: Mapped[int] = mapped_column(ForeignKey("animals.id", ondelete="CASCADE"))
    date: Mapped[date] = mapped_column(Date)
    from_group: Mapped[str | None] = mapped_column(String(48))
    to_group: Mapped[str | None] = mapped_column(String(48))
    reason: Mapped[str | None] = mapped_column(String(48))


class Disposal(SourceMixin, Base):
    __tablename__ = "disposals"
    __table_args__ = (_event_index("disposals"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    animal_id: Mapped[int] = mapped_column(ForeignKey("animals.id", ondelete="CASCADE"))
    date: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(32))  # sale / sale_breeding / cull / forced_cull / death
    kind_raw: Mapped[str | None] = mapped_column(String(48))
    reason: Mapped[str | None] = mapped_column(String(96))
    live_weight: Mapped[float | None] = mapped_column(Float)
    act_no: Mapped[str | None] = mapped_column(String(24))


# ---------------------------------------------------------------- пользователи и аудит


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    login: Mapped[str] = mapped_column(String(48), unique=True)
    full_name: Mapped[str] = mapped_column(String(96))
    role: Mapped[str] = mapped_column(String(16))  # zootech / vet / operator / manager
    password_hash: Mapped[str] = mapped_column(String(256))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class AuditLog(Base):
    """Журнал изменений: кто, когда и что внёс."""

    __tablename__ = "audit_log"
    __table_args__ = (Index("ix_audit_animal", "animal_id", "ts"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    user_name: Mapped[str | None] = mapped_column(String(96))
    role: Mapped[str | None] = mapped_column(String(16))
    action: Mapped[str] = mapped_column(String(24))  # create / update / import / resolve
    entity: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[int | None] = mapped_column(Integer)
    animal_id: Mapped[int | None] = mapped_column(ForeignKey("animals.id", ondelete="SET NULL"))
    summary: Mapped[str] = mapped_column(String(256))
    payload: Mapped[dict | None] = mapped_column(JSON)


# ---------------------------------------------------------------- перенос данных


class ImportRun(Base):
    __tablename__ = "import_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    filename: Mapped[str] = mapped_column(String(256))
    status: Mapped[str] = mapped_column(String(16), default="running")
    stats: Mapped[dict | None] = mapped_column(JSON)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class DataIssue(Base):
    """Замечание к качеству исходных данных, найденное при переносе."""

    __tablename__ = "data_issues"
    __table_args__ = (Index("ix_issue_code", "code"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("import_runs.id", ondelete="CASCADE"))
    sheet: Mapped[str] = mapped_column(String(40))
    row: Mapped[int | None] = mapped_column(Integer)
    severity: Mapped[str] = mapped_column(String(8))  # error / warning / info
    code: Mapped[str] = mapped_column(String(40))
    message: Mapped[str] = mapped_column(String(512))
    animal_id: Mapped[int | None] = mapped_column(ForeignKey("animals.id", ondelete="SET NULL"), index=True)
    raw: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(12), default="open")


class MatchReview(Base):
    """Очередь сверки: запись, животное для которой определено не однозначно."""

    __tablename__ = "match_reviews"
    __table_args__ = (UniqueConstraint("entity", "entity_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("import_runs.id", ondelete="CASCADE"))
    sheet: Mapped[str] = mapped_column(String(40))
    row: Mapped[int | None] = mapped_column(Integer)
    entity: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[int] = mapped_column(Integer)
    raw_ref: Mapped[str] = mapped_column(String(64))
    candidates: Mapped[list] = mapped_column(JSON)  # [{animal_id, score, reasons[]}]
    suggested_animal_id: Mapped[int | None] = mapped_column(Integer)
    confidence: Mapped[float] = mapped_column(Float)
    # auto — принято системой автоматически (можно перепроверить); pending — ждёт решения
    status: Mapped[str] = mapped_column(String(12), index=True)
    resolved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)


class UsageEvent(Base):
    """Использование функций (не изменение данных): открытия AI-сводки и их оценки.

    Нужно, чтобы на пилоте измерить пользу AI-сводки (HADI-цикл 8): кто открывает,
    как часто и считает ли полезной.
    """

    __tablename__ = "usage_events"
    __table_args__ = (Index("ix_usage_kind_ts", "kind", "ts"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    role: Mapped[str | None] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(24))  # ai_summary
    animal_id: Mapped[int | None] = mapped_column(ForeignKey("animals.id", ondelete="SET NULL"))
    engine: Mapped[str | None] = mapped_column(String(16))  # claude / rules
    feedback: Mapped[str | None] = mapped_column(String(12))  # useful / not_useful
    feedback_at: Mapped[datetime | None] = mapped_column(DateTime)
