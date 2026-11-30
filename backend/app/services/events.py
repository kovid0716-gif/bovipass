"""Ввод новых событий в паспорт: проверки предметной области + журнал изменений."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m
from ..etl.normalize import DISPOSAL_TO_STATUS, GROUPS, norm_diagnosis, norm_inj
from .snapshot import invalidate


class DomainError(ValueError):
    """Нарушение правила предметной области — показывается пользователю как есть."""


# ---------------------------------------------------------------- схемы ввода


class _Base(BaseModel):
    date: date

    @field_validator("date")
    @classmethod
    def not_future(cls, v: date) -> date:
        if v > date.today() + timedelta(days=1):
            raise ValueError("Дата события не может быть в будущем")
        return v


class InseminationIn(_Base):
    bull_id: int | None = None
    sexed_semen: bool = False
    technician: str | None = Field(None, max_length=64)
    heat_detection: Literal["наблюдение", "синхронизация"] | None = None
    # Осознанное подтверждение близкородственного спаривания (Генетический щит)
    confirm_inbreeding: bool = False


class PregCheckIn(BaseModel):
    insemination_id: int
    check_date: date
    result: Literal["pregnant", "open"]


class CalvingIn(_Base):
    ease: Literal["easy", "assisted", "difficult"] = "easy"
    calf_sex: Literal["F", "M"] | None = None
    calf_weight: float | None = Field(None, ge=10, le=80)
    calf_inv: int | None = Field(None, ge=1)
    calf_inj: str | None = None
    twins: bool = False
    calf_died: bool = False
    retained_placenta: bool = False


class MilkTestIn(_Base):
    milk_kg: float = Field(ge=0, le=90)
    fat_pct: float | None = Field(None, ge=1, le=9)
    protein_pct: float | None = Field(None, ge=1, le=7)
    scc: float | None = Field(None, ge=0, le=10000)


class TreatmentIn(_Base):
    diagnosis: str = Field(min_length=2, max_length=128)
    drug: str = Field(min_length=2, max_length=64)
    dose: str | None = Field(None, max_length=64)
    route: str | None = Field(None, max_length=32)
    course_days: int = Field(1, ge=1, le=60)
    milk_withdrawal_days: int = Field(0, ge=0, le=60)


class ProcedureIn(_Base):
    kind: Literal["tb", "brucellosis", "leukosis", "fmd", "anthrax", "resp", "other"]
    title: str | None = Field(None, max_length=96)
    drug: str | None = Field(None, max_length=96)
    batch: str | None = Field(None, max_length=24)
    result: Literal["negative", "positive"] | None = None


class MovementIn(_Base):
    to_group: str
    reason: str | None = Field(None, max_length=48)

    @field_validator("to_group")
    @classmethod
    def known_group(cls, v: str) -> str:
        if v not in GROUPS:
            raise ValueError("Неизвестная группа")
        return v


class DisposalIn(_Base):
    kind: Literal["sale", "sale_breeding", "cull", "forced_cull", "death"]
    reason: str = Field(min_length=2, max_length=96)
    live_weight: float | None = Field(None, ge=10, le=1500)
    act_no: str | None = Field(None, max_length=24)


class AnimalIn(BaseModel):
    inj: str
    inv_no: int = Field(ge=1)
    name: str | None = Field(None, max_length=64)
    sex: Literal["F", "M"]
    breed: str | None = Field(None, max_length=64)
    birth_date: date
    origin: str = Field("покупка, Казахстан", max_length=64)
    origin_country_no: str | None = Field(None, max_length=32)
    arrival_date: date | None = None
    group: str

    @field_validator("inj")
    @classmethod
    def valid_inj(cls, v: str) -> str:
        n = norm_inj(v)
        if not n:
            raise ValueError("ИНЖ должен содержать 9 цифр (формат KZT#########)")
        return n


PROCEDURE_TITLES = {
    "tb": ("Туберкулинизация", True),
    "brucellosis": ("Исследование на бруцеллёз", True),
    "leukosis": ("Исследование на лейкоз", True),
    "fmd": ("Вакцинация против ящура", False),
    "anthrax": ("Вакцинация против сибирской язвы", False),
    "resp": ("Вакцинация против ИРТ, ВД, ПГ-3", False),
    "other": ("Ветеринарное мероприятие", False),
}

SCHEMAS: dict[str, type[BaseModel]] = {
    "insemination": InseminationIn, "preg_check": PregCheckIn, "calving": CalvingIn, "milk_test": MilkTestIn,
    "treatment": TreatmentIn, "procedure": ProcedureIn, "movement": MovementIn, "disposal": DisposalIn,
}


# ---------------------------------------------------------------- запись


def audit(session: Session, user: m.User, action: str, entity: str, entity_id: int | None, animal_id: int | None,
          summary: str, payload: dict | None = None) -> None:
    session.add(m.AuditLog(user_id=user.id, user_name=user.full_name, role=user.role, action=action, entity=entity,
                           entity_id=entity_id, animal_id=animal_id, summary=summary, payload=payload))


def _check_alive(a: m.Animal, d: date) -> None:
    if a.status not in ("active", "unknown"):
        raise DomainError(f"Животное выбыло ({a.exit_date:%d.%m.%Y}) — новые события не вносятся"
                          if a.exit_date else "Животное выбыло — новые события не вносятся")
    if a.birth_date and d < a.birth_date:
        raise DomainError("Дата события раньше даты рождения")


def _female(a: m.Animal) -> None:
    if a.sex != "F":
        raise DomainError("Событие возможно только для тёлок и коров")


def add_event(session: Session, user: m.User, animal: m.Animal, kind: str, data: BaseModel) -> dict:
    a = animal
    src = {"created_by_id": user.id, "source_sheet": None}
    if kind == "preg_check":
        assert isinstance(data, PregCheckIn)
        ins = session.get(m.Insemination, data.insemination_id)
        if ins is None or ins.animal_id != a.id:
            raise DomainError("Осеменение не найдено у этого животного")
        if data.check_date < ins.date:
            raise DomainError("Дата УЗИ раньше даты осеменения")
        ins.preg_check_date, ins.preg_result = data.check_date, data.result
        summary = f"УЗИ {data.check_date:%d.%m.%Y}: {'стельная' if data.result == 'pregnant' else 'яловая'}"
        audit(session, user, "update", "insemination", ins.id, a.id, summary, data.model_dump(mode="json"))
        session.commit()
        invalidate()
        return {"id": ins.id, "summary": summary}

    d: date = data.date  # type: ignore[attr-defined]
    _check_alive(a, d)
    obj: object
    if kind == "insemination":
        assert isinstance(data, InseminationIn)
        _female(a)
        if a.birth_date and (d - a.birth_date).days < 300:
            raise DomainError("Слишком молодое животное для осеменения (< 10 мес.)")
        bull = session.get(m.Bull, data.bull_id) if data.bull_id else None
        coef = 0.0
        if bull:
            from .genetics import F_BLOCK, inbreeding
            from .snapshot import get_snapshot

            coef, paths = inbreeding(get_snapshot(session), a.id, bull.id)
            if coef >= F_BLOCK and not data.confirm_inbreeding:
                raise DomainError(f"Генетический щит: {bull.name} — {', '.join(paths)} коровы. "
                                  f"Инбридинг телёнка {coef:.1%}. Выберите другого быка или подтвердите осознанно.")
        obj = m.Insemination(animal_id=a.id, date=d, bull_id=bull.id if bull else None,
                             bull_raw=f"{bull.name} {bull.code}" if bull else None, sexed_semen=data.sexed_semen,
                             technician=data.technician or user.full_name, heat_detection=data.heat_detection, **src)
        summary = f"Осеменение {d:%d.%m.%Y}" + (f", бык {bull.name}" if bull else "") +             (f" (подтверждён инбридинг {coef:.1%})" if coef >= 0.125 else "")
    elif kind == "calving":
        assert isinstance(data, CalvingIn)
        _female(a)
        prev = session.scalars(select(m.Calving).where(m.Calving.animal_id == a.id).order_by(m.Calving.date.desc())).first()
        if prev and (d - prev.date).days < 240:
            raise DomainError(f"Предыдущий отёл был {prev.date:%d.%m.%Y} — интервал меньше 240 дней")
        lact = (prev.lactation_no or 0) + 1 if prev else 1
        calf_id = None
        if data.calf_inv and not data.calf_died:
            busy = session.scalars(select(m.Animal).where(m.Animal.inv_no == data.calf_inv,
                                                          m.Animal.status.in_(("active", "unknown")))).first()
            if busy:
                raise DomainError(f"Инв. № {data.calf_inv} уже носит животное в стаде")
            calf_inj = norm_inj(data.calf_inj) if data.calf_inj else None
            if data.calf_inj and not calf_inj:
                raise DomainError("ИНЖ телёнка должен содержать 9 цифр")
            calf = m.Animal(inj=calf_inj, inv_no=data.calf_inv, sex=data.calf_sex or "U", breed=a.breed,
                            birth_date=d, dam_id=a.id, origin="собственного воспроизводства",
                            group="Профилакторий", status="active", source="manual")
            session.add(calf)
            session.flush()
            session.add(m.InvAssignment(animal_id=calf.id, inv_no=data.calf_inv, valid_from=d))
            calf_id = calf.id
            audit(session, user, "create", "animal", calf.id, calf.id,
                  f"Регистрация телёнка при отёле коровы инв. № {a.inv_no}")
        obj = m.Calving(animal_id=a.id, date=d, lactation_no=lact, ease=data.ease, calf_sex=data.calf_sex,
                        calf_weight=data.calf_weight, calf_inv=data.calf_inv, calf_id=calf_id, twins=data.twins,
                        calf_died=data.calf_died, retained_placenta=data.retained_placenta, **src)
        summary = f"Отёл {d:%d.%m.%Y}, лактация {lact}"
    elif kind == "milk_test":
        assert isinstance(data, MilkTestIn)
        _female(a)
        last_calv = session.scalars(select(m.Calving).where(m.Calving.animal_id == a.id, m.Calving.date <= d)
                                    .order_by(m.Calving.date.desc())).first()
        if last_calv is None:
            raise DomainError("Нет зарегистрированного отёла — корова не в лактации")
        obj = m.MilkTest(animal_id=a.id, date=d, milk_kg=data.milk_kg, fat_pct=data.fat_pct,
                         protein_pct=data.protein_pct, scc=data.scc, dim=(d - last_calv.date).days,
                         lactation_no=last_calv.lactation_no, **src)
        summary = f"Контрольная дойка {d:%d.%m.%Y}: {data.milk_kg} кг"
    elif kind == "treatment":
        assert isinstance(data, TreatmentIn)
        until = d + timedelta(days=data.course_days - 1 + data.milk_withdrawal_days) if data.milk_withdrawal_days else None
        obj = m.Treatment(animal_id=a.id, date=d, diagnosis=norm_diagnosis(data.diagnosis), diagnosis_raw=data.diagnosis,
                          drug=data.drug, dose=data.dose, route=data.route, course_days=data.course_days,
                          milk_withdrawal_days=data.milk_withdrawal_days, withdrawal_until=until, vet=user.full_name,
                          match_method="manual", match_confidence=1.0, **src)
        summary = f"Лечение {d:%d.%m.%Y}: {data.diagnosis}" + (f", молоко не сдавать до {until:%d.%m.%Y}" if until else "")
    elif kind == "procedure":
        assert isinstance(data, ProcedureIn)
        title, is_test = PROCEDURE_TITLES[data.kind]
        if is_test and data.result is None:
            raise DomainError("Для исследования укажите результат")
        obj = m.VetProcedure(animal_id=a.id, date=d, kind=data.kind, title=data.title or title, is_test=is_test,
                             drug=data.drug, batch=data.batch, result=data.result if is_test else None, **src)
        summary = f"{data.title or title} {d:%d.%m.%Y}"
    elif kind == "movement":
        assert isinstance(data, MovementIn)
        if data.to_group == a.group:
            raise DomainError("Животное уже находится в этой группе")
        obj = m.Movement(animal_id=a.id, date=d, from_group=a.group, to_group=data.to_group, reason=data.reason, **src)
        summary = f"Перевод {a.group or '—'} → {data.to_group}"
        a.group = data.to_group
    elif kind == "disposal":
        assert isinstance(data, DisposalIn)
        obj = m.Disposal(animal_id=a.id, date=d, kind=data.kind, kind_raw=data.kind, reason=data.reason,
                         live_weight=data.live_weight, act_no=data.act_no, **src)
        a.status, a.exit_date, a.group = DISPOSAL_TO_STATUS[data.kind], d, None
        summary = f"Выбытие {d:%d.%m.%Y}: {data.reason}"
    else:  # pragma: no cover - защищено маршрутизатором
        raise DomainError("Неизвестный тип события")
    session.add(obj)
    session.flush()
    audit(session, user, "create", kind, obj.id, a.id, summary, data.model_dump(mode="json"))  # type: ignore[attr-defined]
    session.commit()
    invalidate()
    return {"id": obj.id, "summary": summary}  # type: ignore[attr-defined]


def create_animal(session: Session, user: m.User, data: AnimalIn) -> m.Animal:
    if data.group not in GROUPS:
        raise DomainError("Неизвестная группа")
    if session.scalars(select(m.Animal).where(m.Animal.inj == data.inj)).first():
        raise DomainError(f"Животное с ИНЖ {data.inj} уже есть в системе")
    if session.scalars(select(m.Animal).where(m.Animal.inv_no == data.inv_no,
                                              m.Animal.status.in_(("active", "unknown")))).first():
        raise DomainError(f"Инв. № {data.inv_no} уже носит животное в стаде")
    a = m.Animal(**data.model_dump(), status="active", source="manual")
    session.add(a)
    session.flush()
    session.add(m.InvAssignment(animal_id=a.id, inv_no=a.inv_no, valid_from=a.arrival_date or a.birth_date))
    audit(session, user, "create", "animal", a.id, a.id, f"Поступление: ИНЖ {a.inj}, инв. № {a.inv_no}")
    session.commit()
    invalidate()
    return a
