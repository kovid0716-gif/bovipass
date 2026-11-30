"""Животные: поиск, паспорт, ввод событий, справка для продажи/ветконтроля, AI-сводка."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .. import models as m
from ..db import get_session
from ..etl.normalize import STATUS_LABELS, fold, norm_inj
from ..security import can_view, current_user, require_edit, sign_certificate
from ..services import analytics as an
from ..services.ai_summary import summarize
from ..services.events import SCHEMAS, AnimalIn, DomainError, add_event, create_animal
from ..services.passport import build_passport
from ..services.snapshot import get_snapshot
from ..services.usage import record_summary

router = APIRouter(prefix="/api/animals", tags=["animals"])


@router.get("")
def list_animals(
    q: str | None = None,
    group: str | None = None,
    status: str = "active",
    state: str | None = None,
    incomplete: bool = False,
    withdrawal: bool = False,
    sort: str = "inv",
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    user: m.User = Depends(current_user),
    session: Session = Depends(get_session),
):
    snap = get_snapshot(session)
    ref = snap.ref_date
    key = fold(q) if q else None
    inj_q = norm_inj(q) if q else None
    rows = []
    for b in snap.bundles.values():
        a = b.animal
        if status != "all" and a.status != status:
            continue
        if group and a.group != group:
            continue
        if key:
            hay = f"{a.inv_no or ''} {fold(a.name)} {(a.inj or '').lower()}"
            if not (key in hay or (inj_q and a.inj == inj_q)):
                continue
        comp = an.completeness(b, snap)
        if incomplete and comp["complete"]:
            continue
        wd = an.active_withdrawal(b, ref) if a.status == "active" else []
        if withdrawal and not wd:
            continue
        st = an.physiological_state(b, ref)
        if state and st["code"] != state:
            continue
        last_milk = b.milk[-1] if b.milk and (ref - b.milk[-1].date).days <= 45 else None
        rows.append({
            "id": a.id, "inv_no": a.inv_no, "inj": a.inj, "name": a.name, "sex": a.sex, "breed": a.breed,
            "birth_date": a.birth_date.isoformat() if a.birth_date else None, "group": a.group,
            "status": a.status, "status_label": STATUS_LABELS.get(a.status, a.status), "state": st,
            "lactations": len(b.calvings), "last_milk_kg": last_milk.milk_kg if last_milk else None,
            "last_scc": last_milk.scc if last_milk else None,
            "completeness": comp["score"], "complete": comp["complete"],
            "gaps": len([g for g in comp["gaps"] if g["severity"] in ("critical", "major")]),
            "withdrawal_until": max(t.withdrawal_until for t in wd).isoformat() if wd else None,
        })
    sorters = {
        "inv": lambda r: (r["inv_no"] or 0),
        "completeness": lambda r: r["completeness"],
        "milk": lambda r: -(r["last_milk_kg"] or 0),
        "scc": lambda r: -(r["last_scc"] or 0),
    }
    rows.sort(key=sorters.get(sort, sorters["inv"]))
    total = len(rows)
    return {"total": total, "page": page, "size": size, "items": rows[(page - 1) * size: page * size]}


@router.get("/lookup")
def lookup(q: str, user: m.User = Depends(current_user), session: Session = Depends(get_session)):
    """Быстрый поиск для строки поиска: инв. №, ИНЖ или кличка."""
    inj = norm_inj(q)
    conds = [m.Animal.name.ilike(f"%{q}%")]
    if q.isdigit():
        conds.append(m.Animal.inv_no == int(q))
    if inj:
        conds.append(m.Animal.inj == inj)
    found = session.scalars(select(m.Animal).where(or_(*conds))
                            .order_by((m.Animal.status == "active").desc(), m.Animal.inv_no).limit(12)).all()
    return [{"id": a.id, "inv_no": a.inv_no, "inj": a.inj, "name": a.name, "group": a.group,
             "status_label": STATUS_LABELS.get(a.status, a.status)} for a in found]


@router.get("/{animal_id}")
def passport(animal_id: int, user: m.User = Depends(current_user), session: Session = Depends(get_session)):
    p = build_passport(session, get_snapshot(session), animal_id, user.role)
    if p is None:
        raise HTTPException(404, "Животное не найдено")
    return p


@router.post("/{animal_id}/events/{kind}")
def post_event(animal_id: int, kind: str, body: dict, user: m.User = Depends(current_user),
               session: Session = Depends(get_session)):
    if kind not in SCHEMAS:
        raise HTTPException(404, "Неизвестный тип события")
    require_edit(user, kind)
    animal = session.get(m.Animal, animal_id)
    if animal is None:
        raise HTTPException(404, "Животное не найдено")
    try:
        data = SCHEMAS[kind].model_validate(body)
        return add_event(session, user, animal, kind, data)
    except ValidationError as e:
        raise HTTPException(422, "; ".join(err["msg"].removeprefix("Value error, ") for err in e.errors())) from None
    except DomainError as e:
        session.rollback()
        raise HTTPException(409, str(e)) from None


@router.post("")
def post_animal(body: dict, user: m.User = Depends(current_user), session: Session = Depends(get_session)):
    require_edit(user, "animal")
    try:
        a = create_animal(session, user, AnimalIn.model_validate(body))
    except ValidationError as e:
        raise HTTPException(422, "; ".join(err["msg"].removeprefix("Value error, ") for err in e.errors())) from None
    except DomainError as e:
        session.rollback()
        raise HTTPException(409, str(e)) from None
    return {"id": a.id}


@router.post("/{animal_id}/ai-summary")
def ai_summary(animal_id: int, user: m.User = Depends(current_user), session: Session = Depends(get_session)):
    p = build_passport(session, get_snapshot(session), animal_id, user.role)
    if p is None:
        raise HTTPException(404, "Животное не найдено")
    result = summarize(p)
    result["usage_id"] = record_summary(session, user, animal_id, result["engine"])
    return result


@router.get("/{animal_id}/certificate")
def certificate(animal_id: int, user: m.User = Depends(current_user), session: Session = Depends(get_session)):
    """Данные выписки из паспорта для ветконтроля и продажи (происхождение + здоровье)."""
    if not can_view(user, "health"):
        raise HTTPException(403, "Выписку о здоровье формируют зоотехник, ветврач или руководитель")
    snap = get_snapshot(session)
    p = build_passport(session, snap, animal_id, user.role)
    if p is None:
        raise HTTPException(404, "Животное не найдено")
    a = p["animal"]
    issued = date.today().isoformat()
    sig = sign_certificate(a["inj"] or f"id{a['id']}", issued) if a.get("inj") else None
    year_ago = date.fromisoformat(p["ref_date"]).replace(year=date.fromisoformat(p["ref_date"]).year - 1)
    return {
        "issued": issued,
        "ref_date": p["ref_date"],
        "animal": a,
        "origin": p.get("origin"),
        "health_status": p.get("health_status", []),
        "vaccinations_last_year": [x for x in p.get("procedures", []) if not x["is_test"]
                                   and date.fromisoformat(x["date"]) >= year_ago],
        "tests_last_year": [x for x in p.get("procedures", []) if x["is_test"] and date.fromisoformat(x["date"]) >= year_ago],
        "treatments_last_year": [t for t in p.get("treatments", []) if date.fromisoformat(t["date"]) >= year_ago],
        "withdrawal": p.get("withdrawal"),
        "completeness": p["completeness"],
        "verify": {"inj": a.get("inj"), "issued": issued, "sig": sig} if sig else None,
        "issued_by": user.full_name,
    }
