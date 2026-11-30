"""Сборка цифрового паспорта животного (с учётом роли пользователя)."""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m
from ..etl.normalize import DIAGNOSIS_GROUP, DISPOSAL_LABELS, GROUPS, STATUS_LABELS
from ..security import VIEW
from . import analytics as an
from .snapshot import AnimalBundle, Snapshot

EASE = {"easy": "лёгкий", "assisted": "с помощью", "difficult": "тяжёлый"}
SEX = {"F": "тёлка / корова", "M": "бычок", "U": "не указан"}
PREG = {"pregnant": "стельная", "open": "яловая"}
RESULT = {"negative": "отрицательно", "positive": "ПОЛОЖИТЕЛЬНО"}


def _d(x: date | None) -> str | None:
    return x.isoformat() if x else None


def short(a: m.Animal | None) -> dict | None:
    if a is None:
        return None
    return {"id": a.id, "inv_no": a.inv_no, "inj": a.inj, "name": a.name, "sex": a.sex,
            "birth_date": _d(a.birth_date), "status": a.status, "status_label": STATUS_LABELS.get(a.status, a.status)}


def bull_dict(b: m.Bull | None) -> dict | None:
    if b is None:
        return None
    return {"id": b.id, "code": b.code, "name": b.name, "breed": b.breed, "supplier": b.supplier, "country": b.country}


def lactations(b: AnimalBundle) -> list[dict]:
    """Удои по лактациям. Удой за 305 дней — метод интервалов между контрольными дойками (ICAR, TIM)."""
    out = []
    for i, c in enumerate(b.calvings):
        nxt = b.calvings[i + 1].date if i + 1 < len(b.calvings) else None
        tests = [t for t in b.milk if t.date >= c.date and (nxt is None or t.date < nxt)]
        pts = [(t.dim if t.dim is not None else (t.date - c.date).days, t.milk_kg) for t in tests if t.milk_kg]
        pts = [(d, y) for d, y in pts if d <= 305]
        total = None
        if len(pts) >= 2:
            total = pts[0][1] * pts[0][0]  # от отёла до первой дойки
            for (d1, y1), (d2, y2) in zip(pts, pts[1:]):
                total += (y1 + y2) / 2 * (d2 - d1)
            total = round(total)
        fats = [t.fat_pct for t in tests if t.fat_pct]
        prots = [t.protein_pct for t in tests if t.protein_pct]
        out.append({
            "no": c.lactation_no or i + 1,
            "calving_date": _d(c.date),
            "tests": [{"date": _d(t.date), "dim": t.dim, "milk_kg": t.milk_kg, "fat_pct": t.fat_pct,
                       "protein_pct": t.protein_pct, "scc": t.scc} for t in tests],
            "yield_to_date_kg": total,
            "complete_305": bool(pts and pts[-1][0] >= 270),
            "peak_kg": max((y for _, y in pts), default=None),
            "avg_fat": round(sum(fats) / len(fats), 2) if fats else None,
            "avg_protein": round(sum(prots) / len(prots), 2) if prots else None,
        })
    return out


def timeline(b: AnimalBundle, sections: set[str]) -> list[dict]:
    a = b.animal
    ev: list[dict] = []
    if a.birth_date:
        ev.append({"date": _d(a.birth_date), "type": "birth", "title": "Рождение", "section": "identity",
                   "details": a.origin or ""})
    if a.arrival_date:
        ev.append({"date": _d(a.arrival_date), "type": "arrival", "title": "Поступление на комплекс",
                   "section": "identity", "details": a.origin or ""})
    for x in b.inseminations:
        ev.append({"date": _d(x.date), "type": "insemination", "title": "Осеменение", "section": "reproduction",
                   "details": f"{x.bull.name + ' ' + x.bull.code if x.bull else x.bull_raw or ''}"
                              f"{' · сексированное семя' if x.sexed_semen else ''} · {x.technician or ''}"
                              f"{' · УЗИ ' + x.preg_check_date.strftime('%d.%m.%Y') + ': ' + PREG.get(x.preg_result, '') if x.preg_check_date and x.preg_result else ''}"})
    for x in b.calvings:
        extras = [EASE.get(x.ease or "", ""), "двойня" if x.twins else "", "телёнок не выжил" if x.calf_died else "",
                  "задержание последа" if x.retained_placenta else ""]
        ev.append({"date": _d(x.date), "type": "calving", "title": f"Отёл (лактация {x.lactation_no})",
                   "section": "calvings",
                   "details": f"{'тёлочка' if x.calf_sex == 'F' else 'бычок' if x.calf_sex == 'M' else 'телёнок'}"
                              f"{f', {x.calf_weight:g} кг' if x.calf_weight else ''}"
                              f"{f', инв. № {x.calf_inv}' if x.calf_inv else ''} · " + ", ".join(e for e in extras if e),
                   "link_animal_id": x.calf_id})
    for x in b.treatments:
        ev.append({"date": _d(x.date), "type": "treatment", "title": x.diagnosis, "section": "health",
                   "details": f"{x.drug or ''} {x.dose or ''} · {x.course_days or 1} дн. · {x.vet or ''}"
                              f"{f' · молоко не сдавать до {x.withdrawal_until:%d.%m.%Y}' if x.withdrawal_until else ''}"})
    for x in b.procedures:
        ev.append({"date": _d(x.date), "type": "test" if x.is_test else "vaccination", "title": x.title,
                   "section": "health",
                   "details": f"{x.drug or ''} · серия {x.batch or '—'}"
                              f"{' · ' + RESULT.get(x.result, '') if x.result else ''}",
                   "alert": x.result == "positive"})
    for x in b.movements:
        ev.append({"date": _d(x.date), "type": "movement", "title": f"Перевод: {x.to_group or '—'}", "section": "movements",
                   "details": f"из «{x.from_group or '—'}» · {x.reason or ''}"})
    for x in b.disposals:
        ev.append({"date": _d(x.date), "type": "disposal", "title": DISPOSAL_LABELS.get(x.kind, x.kind),
                   "section": "disposal", "details": f"{x.reason or ''} · акт {x.act_no or '—'}"})
    # контрольные дойки показываются в разделе удоев, чтобы не засорять ленту
    visible = sections | ({"health"} if "withdrawal" in sections else set())
    ev = [e for e in ev if e["section"] in visible]
    if "health" not in sections:  # оператор видит только факт лечения и срок ожидания по молоку
        ev = [e for e in ev if e["section"] != "health" or e["type"] == "treatment"]
        for e in ev:
            if e["type"] == "treatment":
                e["title"] = "Лечение (ветслужба)"
                e["details"] = e["details"].split("·")[-1].strip() if "молоко" in e["details"] else "без ограничений по молоку"
    ev.sort(key=lambda e: e["date"] or "", reverse=True)
    return ev


def build_passport(session: Session, snap: Snapshot, animal_id: int, role: str) -> dict | None:
    b = snap.bundles.get(animal_id)
    if b is None:
        return None
    a = b.animal
    ref = snap.ref_date
    sections = VIEW[role]
    dam = session.get(m.Animal, a.dam_id) if a.dam_id else None
    offspring = session.scalars(select(m.Animal).where(m.Animal.dam_id == a.id).order_by(m.Animal.birth_date)).all()
    inv_hist = session.scalars(select(m.InvAssignment).where(m.InvAssignment.inv_no == a.inv_no)
                               .order_by(m.InvAssignment.valid_from)).all() if a.inv_no is not None else []
    other_holders = [h for h in inv_hist if h.animal_id != a.id]

    withdrawal = [{"drug": t.drug, "until": _d(t.withdrawal_until), "treated": _d(t.date)}
                  for t in an.active_withdrawal(b, ref)]
    out: dict = {
        "ref_date": ref.isoformat(),
        "sections": sorted(sections),
        "animal": {
            **short(a),
            "sex_label": SEX.get(a.sex, a.sex),
            "breed": a.breed,
            "age_days": an.age_days(b, min(a.exit_date or ref, ref)),
            "group": a.group,
            "group_category": GROUPS.get(a.group or "", None),
            "origin": a.origin,
            "origin_country_no": a.origin_country_no,
            "arrival_date": _d(a.arrival_date),
            "exit_date": _d(a.exit_date),
            "note": a.note,
            "source": a.source,
            "state": an.physiological_state(b, ref),
        },
        "completeness": an.completeness(b, snap),
        "withdrawal": withdrawal,
        "signals": an.milk_signals(b, snap),
        "inv_reuse": [{"animal_id": h.animal_id, "from": _d(h.valid_from), "to": _d(h.valid_to)} for h in other_holders],
        "timeline": timeline(b, sections),
    }
    if "origin" in sections:
        out["origin"] = {
            "dam": short(dam),
            "sire": bull_dict(a.sire),
            "sire_raw": a.sire_raw,
            "maternal_grandsire": bull_dict(dam.sire) if dam else None,
            "maternal_granddam": short(session.get(m.Animal, dam.dam_id)) if dam and dam.dam_id else None,
            "offspring": [short(o) for o in offspring],
        }
    if "reproduction" in sections:
        out["inseminations"] = [{"id": x.id, "date": _d(x.date), "bull": bull_dict(x.bull), "bull_raw": x.bull_raw,
                                 "sexed": x.sexed_semen, "technician": x.technician, "heat": x.heat_detection,
                                 "preg_check_date": _d(x.preg_check_date), "preg_result": x.preg_result}
                                for x in reversed(b.inseminations)]
    if "calvings" in sections:
        out["calvings"] = [{"date": _d(x.date), "lactation_no": x.lactation_no, "ease": EASE.get(x.ease or "", None),
                            "calf_sex": x.calf_sex, "calf_weight": x.calf_weight, "calf_inv": x.calf_inv,
                            "calf_id": x.calf_id, "twins": x.twins, "calf_died": x.calf_died,
                            "retained_placenta": x.retained_placenta} for x in reversed(b.calvings)]
    if "milk" in sections:
        out["lactations"] = list(reversed(lactations(b)))
    if "health" in sections:
        out["treatments"] = [{"date": _d(x.date), "diagnosis": x.diagnosis, "group": DIAGNOSIS_GROUP.get(x.diagnosis),
                              "diagnosis_raw": x.diagnosis_raw, "drug": x.drug, "dose": x.dose, "route": x.route,
                              "course_days": x.course_days, "withdrawal_days": x.milk_withdrawal_days,
                              "withdrawal_until": _d(x.withdrawal_until), "vet": x.vet,
                              "match_method": x.match_method, "match_confidence": x.match_confidence}
                             for x in reversed(b.treatments)]
        latest: dict[str, dict] = {}
        for p in b.procedures:
            latest[p.kind] = {"kind": p.kind, "title": p.title, "date": _d(p.date), "result": p.result,
                              "is_test": p.is_test, "batch": p.batch, "drug": p.drug}
        out["health_status"] = list(latest.values())
        out["procedures"] = [{"date": _d(p.date), "title": p.title, "kind": p.kind, "result": p.result,
                              "batch": p.batch, "drug": p.drug, "is_test": p.is_test} for p in reversed(b.procedures)]
    if "movements" in sections:
        out["movements"] = [{"date": _d(x.date), "from": x.from_group, "to": x.to_group, "reason": x.reason}
                            for x in reversed(b.movements)]
    if "disposal" in sections:
        out["disposals"] = [{"date": _d(x.date), "kind": DISPOSAL_LABELS.get(x.kind, x.kind), "reason": x.reason,
                             "live_weight": x.live_weight, "act_no": x.act_no} for x in b.disposals]
    if "quality" in sections:
        out["issues"] = [{"id": i.id, "severity": i.severity, "code": i.code, "message": i.message, "sheet": i.sheet,
                          "row": i.row} for i in b.open_issues]
    if "audit" in sections:
        out["audit"] = [{"ts": x.ts.isoformat(timespec="minutes"), "user": x.user_name, "role": x.role,
                         "action": x.action, "summary": x.summary}
                        for x in session.scalars(select(m.AuditLog).where(m.AuditLog.animal_id == a.id)
                                                 .order_by(m.AuditLog.ts.desc()).limit(50))]
    return out
