"""«Генетический щит» — подбор быка без близкородственного спаривания.

Находка команды в данных заказчика: в журнале осеменений сотни случаев, когда
корову осеменяли семенем её собственного отца или деда по матери. Телёнок от
такого спаривания имеет коэффициент инбридинга 25 % / 12,5 %, что связано со
снижением удоя, плодовитости и жизнеспособности (инбредная депрессия).

Коэффициент инбридинга будущего телёнка считается по Райту для общего предка —
быка: если бык стоит в родословной коровы в поколении g (1 — отец, 2 — дед),
то F = (1/2)^(g+1) за каждый путь. Родословная быков-производителей в данных
не ведётся, поэтому учитываются только пути через корову (это нижняя оценка).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from .. import models as m
from .snapshot import Snapshot

F_WARN = 0.0625   # не рекомендуется
F_BLOCK = 0.125   # требует письменного подтверждения
PRIOR_WEIGHT = 30  # сглаживание оплодотворяемости к среднему по стаду


@dataclass
class AncestorPath:
    bull_id: int
    generation: int
    path: str


def bull_ancestors(snap: Snapshot, animal_id: int, max_gen: int = 4) -> list[AncestorPath]:
    """Быки в родословной животного (через известных матерей)."""
    out: list[AncestorPath] = []

    def walk(aid: int | None, gen: int, label: str) -> None:
        if aid is None or gen > max_gen:
            return
        b = snap.bundles.get(aid)
        if b is None:
            return
        a = b.animal
        if a.sire_id:
            out.append(AncestorPath(a.sire_id, gen, f"{label}отец" if label else "отец"))
        walk(a.dam_id, gen + 1, f"{label}мать → " if label else "мать → ")

    walk(animal_id, 1, "")
    return out


def inbreeding(snap: Snapshot, cow_id: int, bull_id: int) -> tuple[float, list[str]]:
    paths = [p for p in bull_ancestors(snap, cow_id) if p.bull_id == bull_id]
    coef = sum(0.5 ** (p.generation + 1) for p in paths)
    return round(coef, 4), [p.path for p in paths]


def _is_beef(bull: m.Bull) -> bool:
    return "ангус" in (bull.breed or "").lower()


def bull_stats(snap: Snapshot, bulls: list[m.Bull]) -> dict[int, dict]:
    """Фактические показатели быков на этом комплексе."""
    ins_total: dict[int, int] = defaultdict(int)
    ins_preg: dict[int, int] = defaultdict(int)
    daughters: dict[int, list[float]] = defaultdict(list)
    daughter_count: dict[int, int] = defaultdict(int)
    for b in snap.bundles.values():
        for i in b.inseminations:
            if i.bull_id and i.preg_result:
                ins_total[i.bull_id] += 1
                ins_preg[i.bull_id] += i.preg_result == "pregnant"
        a = b.animal
        if a.sire_id and a.sex == "F":
            daughter_count[a.sire_id] += 1
            first = [t.milk_kg for t in b.milk if t.lactation_no == 1 and t.milk_kg and (t.dim or 0) <= 305]
            if len(first) >= 3:
                daughters[a.sire_id].append(sum(first) / len(first))
    herd_rate = (sum(ins_preg.values()) / sum(ins_total.values())) if ins_total else 0.4
    all_yields = [y for ys in daughters.values() for y in ys]
    herd_yield = sum(all_yields) / len(all_yields) if all_yields else None
    out = {}
    for bull in bulls:
        n, k = ins_total[bull.id], ins_preg[bull.id]
        smooth = (k + PRIOR_WEIGHT * herd_rate) / (n + PRIOR_WEIGHT)
        ys = daughters[bull.id]
        out[bull.id] = {
            "id": bull.id, "code": bull.code, "name": bull.name, "breed": bull.breed,
            "supplier": bull.supplier, "country": bull.country, "beef": _is_beef(bull),
            "inseminations": n, "pregnancies": k,
            "conception_rate": round(k / n, 3) if n else None,
            "conception_smoothed": round(smooth, 3),
            "daughters": daughter_count[bull.id],
            "daughters_in_milk": len(ys),
            "daughters_first_lact_milk": round(sum(ys) / len(ys), 1) if ys else None,
        }
    for s in out.values():
        s["herd_conception_rate"] = round(herd_rate, 3)
        s["herd_first_lact_milk"] = round(herd_yield, 1) if herd_yield else None
    return out


def advise(snap: Snapshot, cow_id: int, bulls: list[m.Bull]) -> dict:
    """Рейтинг быков для конкретной коровы: сначала безопасность, затем результат."""
    stats = bull_stats(snap, bulls)
    rows = []
    for bull in bulls:
        s = dict(stats[bull.id])
        coef, paths = inbreeding(snap, cow_id, bull.id)
        reasons: list[str] = []
        score = 0.0
        if s["herd_conception_rate"]:
            rel_c = s["conception_smoothed"] / s["herd_conception_rate"] - 1
            score += rel_c * 100
            if abs(rel_c) >= 0.05:
                reasons.append(f"оплодотворяемость {s['conception_rate']:.0%} "
                               f"({'выше' if rel_c > 0 else 'ниже'} средней по стаду {s['herd_conception_rate']:.0%})"
                               if s["conception_rate"] is not None else "нет данных об оплодотворяемости")
        if s["daughters_first_lact_milk"] and s["herd_first_lact_milk"] and s["daughters_in_milk"] >= 5:
            rel_y = s["daughters_first_lact_milk"] / s["herd_first_lact_milk"] - 1
            score += rel_y * 100
            reasons.append(f"дочери в 1-й лактации: {s['daughters_first_lact_milk']} кг/сут "
                           f"({s['daughters_in_milk']} гол.)")
        level = "ok"
        if coef >= F_BLOCK:
            level = "block"
            reasons.insert(0, f"близкородственное спаривание: бык — {', '.join(paths)} коровы, инбридинг телёнка {coef:.1%}")
        elif coef >= F_WARN:
            level = "warn"
            reasons.insert(0, f"родство: бык — {', '.join(paths)} коровы, инбридинг телёнка {coef:.2%}")
        elif coef > 0:
            reasons.insert(0, f"дальнее родство ({', '.join(paths)}), инбридинг {coef:.2%}")
        if s["beef"]:
            reasons.append("мясная порода: тёлочки не пойдут на ремонт дойного стада")
            score -= 25
        rows.append({**s, "inbreeding": coef, "level": level, "score": round(score, 1), "reasons": reasons})
    order = {"ok": 0, "warn": 1, "block": 2}
    rows.sort(key=lambda r: (order[r["level"]], r["beef"], -r["score"]))
    return {"cow_id": cow_id, "bulls": rows, "thresholds": {"warn": F_WARN, "block": F_BLOCK}}


def audit(snap: Snapshot, bulls: list[m.Bull]) -> dict:
    """Генетический аудит стада: близкородственные осеменения и инбредные животные."""
    by_year: dict[int, dict[str, int]] = defaultdict(lambda: {"total": 0, "warn": 0, "block": 0})
    recent: list[dict] = []
    ref = snap.ref_date
    for b in snap.bundles.values():
        for ins in b.inseminations:
            if not ins.bull_id:
                continue
            coef, paths = inbreeding(snap, b.animal.id, ins.bull_id)
            y = by_year[ins.date.year]
            y["total"] += 1
            if coef >= F_BLOCK:
                y["block"] += 1
            elif coef >= F_WARN:
                y["warn"] += 1
            if coef >= F_WARN and (ref - ins.date).days <= 365:
                recent.append({"animal_id": b.animal.id, "inv_no": b.animal.inv_no, "name": b.animal.name,
                               "date": ins.date.isoformat(), "bull": ins.bull.name if ins.bull else ins.bull_raw,
                               "inbreeding": coef, "path": ", ".join(paths), "technician": ins.technician,
                               "result": ins.preg_result})
    # Животные в стаде, рождённые от близкородственного спаривания
    inbred_active = []
    for b in snap.bundles.values():
        a = b.animal
        if a.status != "active" or not a.sire_id or not a.dam_id:
            continue
        coef, paths = inbreeding(snap, a.dam_id, a.sire_id)
        if coef >= F_WARN:
            inbred_active.append({"animal_id": a.id, "inv_no": a.inv_no, "name": a.name, "group": a.group,
                                  "birth_date": a.birth_date.isoformat() if a.birth_date else None,
                                  "inbreeding": coef, "path": f"отец телёнка — {', '.join(paths)} его матери"})
    recent.sort(key=lambda r: r["date"], reverse=True)
    inbred_active.sort(key=lambda r: -r["inbreeding"])
    totals = {"total": sum(v["total"] for v in by_year.values()), "warn": sum(v["warn"] for v in by_year.values()),
              "block": sum(v["block"] for v in by_year.values())}
    return {
        "ref_date": ref.isoformat(),
        "totals": totals,
        "by_year": [{"year": k, **v} for k, v in sorted(by_year.items())],
        "recent_risky": recent,
        "inbred_active": inbred_active,
        "bulls": sorted(bull_stats(snap, bulls).values(), key=lambda s: -(s["conception_smoothed"] or 0)),
    }

