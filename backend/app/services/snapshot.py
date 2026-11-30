"""Снимок стада в памяти для аналитики (картина по стаду, полнота, календарь).

Снимок строится одним проходом по таблицам и кешируется до первой записи
(`invalidate()`). На объёме комплекса (2–3 тыс. голов, ~100 тыс. событий)
построение занимает доли секунды; для многосерверного развёртывания кеш
заменяется материализованными представлениями (см. docs/ARCHITECTURE.md).
"""
from __future__ import annotations

import threading
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from statistics import median

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models as m
from ..config import settings


@dataclass
class AnimalBundle:
    animal: m.Animal
    calvings: list[m.Calving] = field(default_factory=list)
    inseminations: list[m.Insemination] = field(default_factory=list)
    milk: list[m.MilkTest] = field(default_factory=list)
    treatments: list[m.Treatment] = field(default_factory=list)
    procedures: list[m.VetProcedure] = field(default_factory=list)
    movements: list[m.Movement] = field(default_factory=list)
    disposals: list[m.Disposal] = field(default_factory=list)
    open_issues: list[m.DataIssue] = field(default_factory=list)


@dataclass
class LactationCurve:
    """Медианный удой стада по номеру лактации (1 / 2+) и 30-дневным отрезкам DIM."""

    medians: dict[tuple[int, int], float]

    def expected(self, lactation_no: int | None, dim: int | None) -> float | None:
        if dim is None:
            return None
        key = (1 if (lactation_no or 1) <= 1 else 2, min(dim // 30, 11))
        return self.medians.get(key)


@dataclass
class Snapshot:
    ref_date: date
    bundles: dict[int, AnimalBundle]
    herd_test_months: set[tuple[int, int]]
    curve: LactationCurve
    data_start: date | None
    memo: dict = field(default_factory=dict)  # кеш вычислений в пределах снимка


_lock = threading.Lock()
_cache: dict[str, Snapshot] = {}
_version = 0


def invalidate() -> None:
    global _version
    with _lock:
        _version += 1
        _cache.clear()


def compute_ref_date(session: Session) -> date:
    if settings.reference_date == "today":
        return date.today()
    if settings.reference_date != "auto":
        return date.fromisoformat(settings.reference_date)
    candidates = [
        session.scalar(select(func.max(m.Movement.date))),
        session.scalar(select(func.max(m.MilkTest.date))),
        session.scalar(select(func.max(m.Treatment.date))),
    ]
    found = [c for c in candidates if c]
    return max(found) if found else date.today()


def get_snapshot(session: Session) -> Snapshot:
    key = f"v{_version}"
    snap = _cache.get(key)
    if snap is not None:
        return snap
    snap = _build(session)
    with _lock:
        _cache[key] = snap
    return snap


def _build(session: Session) -> Snapshot:
    bundles = {a.id: AnimalBundle(a) for a in session.scalars(select(m.Animal))}

    def attach(model, attr: str) -> None:
        for ev in session.scalars(select(model).order_by(model.date)):
            if ev.animal_id in bundles:
                getattr(bundles[ev.animal_id], attr).append(ev)

    attach(m.Calving, "calvings")
    attach(m.Insemination, "inseminations")
    attach(m.MilkTest, "milk")
    attach(m.Treatment, "treatments")
    attach(m.VetProcedure, "procedures")
    attach(m.Movement, "movements")
    attach(m.Disposal, "disposals")
    for issue in session.scalars(
        select(m.DataIssue).where(m.DataIssue.status == "open", m.DataIssue.animal_id.is_not(None))
    ):
        if issue.animal_id in bundles:
            bundles[issue.animal_id].open_issues.append(issue)

    months: set[tuple[int, int]] = set()
    by_key: dict[tuple[int, int], list[float]] = defaultdict(list)
    for b in bundles.values():
        for t in b.milk:
            months.add((t.date.year, t.date.month))
            if t.milk_kg is not None and t.dim is not None:
                key = (1 if (t.lactation_no or 1) <= 1 else 2, min(t.dim // 30, 11))
                by_key[key].append(t.milk_kg)
    curve = LactationCurve({k: round(median(v), 1) for k, v in by_key.items() if len(v) >= 20})
    starts = [b.milk[0].date for b in bundles.values() if b.milk]
    return Snapshot(
        ref_date=compute_ref_date(session),
        bundles=bundles,
        herd_test_months=months,
        curve=curve,
        data_start=min(starts) if starts else None,
    )
