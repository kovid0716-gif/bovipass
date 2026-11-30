"""Бизнес-логика стада: состояние животного, полнота истории, сигналы, календарь работ.

Все правила — явные и объяснимые; пороги вынесены в константы, чтобы
зоотехник комплекса мог их скорректировать при пилоте.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import date, timedelta

from ..etl.normalize import DIAGNOSIS_GROUP, GROUP_ORDER, GROUPS, STATUS_LABELS
from .snapshot import AnimalBundle, Snapshot

# --------------------------------------------------------------- пороги (настраиваемые)
GESTATION_DAYS = 280          # средняя продолжительность стельности
DRY_OFF_BEFORE_CALVING = 60   # запуск за 60 дней до отёла
PREG_CHECK_FROM, PREG_CHECK_TO = 28, 45  # окно УЗИ после осеменения, дни
PREG_CHECK_OVERDUE = 60
OPEN_DAYS_ALERT = 90          # не осеменена после отёла дольше N дней
HEIFER_BREEDING_AGE_DAYS = 480  # ~16 мес.
SCC_ALERT = 200               # тыс./мл — признак субклинического мастита
MILK_DROP_RATIO = 0.75        # удой ниже 75 % от предыдущей дойки и от ожидаемого по кривой
VET_TEST_INTERVAL_DAYS = 365
VET_TEST_MIN_AGE_DAYS = 180
LACTATION_LENGTH = 305


@dataclass
class Gap:
    code: str
    severity: str  # critical / major / minor
    text: str
    section: str


WEIGHTS = {"critical": 25, "major": 10, "minor": 3}


def age_days(b: AnimalBundle, on: date) -> int | None:
    return (on - b.animal.birth_date).days if b.animal.birth_date else None


def last_calving_before(b: AnimalBundle, on: date):
    prior = [c for c in b.calvings if c.date <= on]
    return prior[-1] if prior else None


def open_pregnancy(b: AnimalBundle, on: date):
    """Последнее осеменение с подтверждённой стельностью, после которого ещё не было отёла."""
    last_calv = last_calving_before(b, on)
    for ins in reversed(b.inseminations):
        if ins.date > on:
            continue
        if last_calv and ins.date <= last_calv.date:
            return None
        if ins.preg_result == "pregnant":
            return ins
    return None


def physiological_state(b: AnimalBundle, on: date) -> dict:
    """Производственное состояние: для доски стада и паспорта."""
    a = b.animal
    if a.status not in ("active",):
        return {"code": "out", "label": STATUS_LABELS.get(a.status, a.status)}
    if a.sex == "M":
        return {"code": "bull_calf", "label": "бычок"}
    age = age_days(b, on) or 0
    last_calv = last_calving_before(b, on)
    preg = open_pregnancy(b, on)
    pending = [i for i in b.inseminations if i.date <= on and i.preg_result is None
               and (not last_calv or i.date > last_calv.date)]
    if last_calv is None:
        if preg:
            return {"code": "heifer_pregnant", "label": "нетель (стельная)",
                    "expected_calving": (preg.date + timedelta(days=GESTATION_DAYS)).isoformat()}
        if pending:
            return {"code": "heifer_inseminated", "label": "тёлка осеменена, ждёт УЗИ"}
        if age < 365:
            return {"code": "calf", "label": "телёнок / молодняк"}
        return {"code": "heifer_open", "label": "ремонтная тёлка"}
    dim = (on - last_calv.date).days
    dry = a.group in ("Сухостой", "Родильное")
    if preg:
        exp = preg.date + timedelta(days=GESTATION_DAYS)
        if dry:
            return {"code": "dry", "label": "сухостойная (стельная)", "expected_calving": exp.isoformat()}
        return {"code": "milking_pregnant", "label": "дойная, стельная", "dim": dim, "expected_calving": exp.isoformat()}
    if pending:
        return {"code": "milking_inseminated", "label": "дойная, осеменена", "dim": dim}
    if dry:
        return {"code": "dry_open", "label": "сухостойная, не стельная"}
    return {"code": "milking_open", "label": "дойная, не осеменена", "dim": dim}


# --------------------------------------------------------------- полнота истории


def completeness(b: AnimalBundle, snap: Snapshot) -> dict:
    key = ("completeness", b.animal.id)
    if key not in snap.memo:
        snap.memo[key] = _completeness(b, snap)
    return snap.memo[key]


def _completeness(b: AnimalBundle, snap: Snapshot) -> dict:
    a, ref = b.animal, snap.ref_date
    gaps: list[Gap] = []
    end = min(a.exit_date or ref, ref)

    if not a.inj:
        gaps.append(Gap("no_inj", "critical", "Нет ИНЖ (номера ушной бирки)", "identity"))
    if not a.birth_date:
        gaps.append(Gap("no_birth", "major", "Не указана дата рождения", "identity"))
    if a.source == "reconstructed":
        gaps.append(Gap("not_in_registry", "major", "Животного нет в реестре — карточка восстановлена по событиям", "identity"))
    own = (a.origin or "").startswith("собствен")
    if own and not a.dam_id:
        gaps.append(Gap("no_dam", "major", "Не указана мать", "origin"))
    if own and not a.sire_id:
        gaps.append(Gap("no_sire", "major", "Не указан отец (бык)", "origin"))
    if a.origin and not own and a.origin.startswith("импорт") and not a.origin_country_no:
        gaps.append(Gap("no_country_no", "minor", "Нет номера животного в стране происхождения", "origin"))
    if a.status == "active" and not a.group:
        gaps.append(Gap("no_group", "major", "Неизвестна текущая группа", "movements"))
    if a.status == "unknown":
        gaps.append(Gap("status_unknown", "critical", "Статус животного не подтверждён (нет в реестре и в актах выбытия)", "identity"))

    # Контрольные дойки по каждой лактации
    calvings = b.calvings
    test_months = {(t.date.year, t.date.month) for t in b.milk}
    missing_months: list[date] = []
    for i, c in enumerate(calvings):
        lact_end = c.date + timedelta(days=LACTATION_LENGTH)
        if i + 1 < len(calvings):
            lact_end = min(lact_end, calvings[i + 1].date - timedelta(days=DRY_OFF_BEFORE_CALVING))
        dry_moves = [mv.date for mv in b.movements if mv.date > c.date and mv.to_group in ("Сухостой",)]
        if dry_moves:
            lact_end = min(lact_end, dry_moves[0])
        lact_end = min(lact_end, end)
        cur = date(c.date.year, c.date.month, 1)
        while cur <= lact_end:
            month_start = cur
            nxt = date(cur.year + (cur.month == 12), cur.month % 12 + 1, 1)
            # месяц учитываем, если корова доилась весь месяц и в стаде был контрольный день
            if month_start >= c.date + timedelta(days=5) and nxt - timedelta(days=1) <= lact_end:
                if (cur.year, cur.month) in snap.herd_test_months and (cur.year, cur.month) not in test_months:
                    missing_months.append(cur)
            cur = nxt
    for mm in missing_months[-6:]:
        gaps.append(Gap("no_milk_test", "major", f"Нет контрольной дойки за {_month_ru(mm)}", "milk"))
    if len(missing_months) > 6:
        gaps.append(Gap("no_milk_test", "major", f"…и ещё {len(missing_months) - 6} мес. без контрольной дойки", "milk"))

    # Осеменения без результата УЗИ
    for ins in b.inseminations:
        later = [c for c in calvings if c.date > ins.date]
        if ins.preg_result is None and (end - ins.date).days > PREG_CHECK_OVERDUE and not later:
            gaps.append(Gap("no_preg_check", "major",
                            f"Осеменение {ins.date:%d.%m.%Y}: нет результата УЗИ", "reproduction"))

    # Отёл без записи об осеменении (журнал осеменений ведётся с 06.2022)
    for c in calvings:
        if c.date < date(2023, 4, 1):
            continue
        if not any(240 <= (c.date - i.date).days <= 300 for i in b.inseminations):
            gaps.append(Gap("calving_without_insemination", "minor",
                            f"Отёл {c.date:%d.%m.%Y}: нет записи об осеменении", "reproduction"))

    # Обязательные исследования
    if a.status == "active" and (age_days(b, ref) or 0) >= VET_TEST_MIN_AGE_DAYS:
        for kind, title in (("tb", "туберкулёз"), ("brucellosis", "бруцеллёз")):
            last = [p.date for p in b.procedures if p.kind == kind]
            if not last or (ref - last[-1]).days > VET_TEST_INTERVAL_DAYS:
                gaps.append(Gap(f"no_{kind}", "major", f"Нет исследования на {title} за последние 12 мес.", "health"))

    # Открытые замечания переноса данных
    for issue in b.open_issues:
        if issue.severity in ("error", "warning") and issue.code not in ("positive_test",):
            gaps.append(Gap(f"issue_{issue.code}", "critical" if issue.severity == "error" else "minor",
                            f"Замечание переноса: {issue.message}", "data"))

    score = max(0, 100 - sum(WEIGHTS[g.severity] for g in gaps))
    return {
        "score": score,
        "complete": not any(g.severity in ("critical", "major") for g in gaps),
        "gaps": [asdict(g) for g in gaps],
    }


_MONTHS = ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август",
           "сентябрь", "октябрь", "ноябрь", "декабрь"]


def _month_ru(d: date) -> str:
    return f"{_MONTHS[d.month - 1]} {d.year}"


# --------------------------------------------------------------- сигналы здоровья и удоя


def milk_signals(b: AnimalBundle, snap: Snapshot) -> list[dict]:
    """Сигналы по последней контрольной дойке (статистическая модель лактационной кривой стада)."""
    if b.animal.status != "active" or not b.milk:
        return []
    last = b.milk[-1]
    if (snap.ref_date - last.date).days > 45:
        return []
    out = []
    if last.scc and last.scc > SCC_ALERT:
        out.append({"code": "high_scc", "level": "warning",
                    "text": f"Соматические клетки {int(last.scc)} тыс./мл (> {SCC_ALERT}) — риск субклинического мастита",
                    "date": last.date.isoformat()})
    prev = [t for t in b.milk[:-1] if t.lactation_no == last.lactation_no and t.milk_kg]
    expected = snap.curve.expected(last.lactation_no, last.dim)
    if last.milk_kg and prev and expected and (last.dim or 0) < 250:
        p = prev[-1].milk_kg
        if last.milk_kg < p * MILK_DROP_RATIO and last.milk_kg < expected * MILK_DROP_RATIO:
            out.append({"code": "milk_drop", "level": "warning",
                        "text": (f"Удой {last.milk_kg:.1f} кг: на {100 - last.milk_kg / p * 100:.0f}% ниже прошлой дойки "
                                 f"и ниже ожидаемого по кривой стада ({expected:.1f} кг при DIM {last.dim})"),
                        "date": last.date.isoformat()})
    return out


def active_withdrawal(b: AnimalBundle, on: date) -> list:
    return [t for t in b.treatments if t.withdrawal_until and t.date <= on <= t.withdrawal_until]


# --------------------------------------------------------------- календарь работ


def tasks(snap: Snapshot) -> dict:
    ref = snap.ref_date
    out: dict[str, list[dict]] = defaultdict(list)

    def card(b: AnimalBundle) -> dict:
        a = b.animal
        return {"animal_id": a.id, "inv_no": a.inv_no, "inj": a.inj, "name": a.name, "group": a.group}

    for b in snap.bundles.values():
        a = b.animal
        if a.status != "active":
            continue
        # Ожидание по молоку (антибиотики) — главная находка доп. задания
        for t in active_withdrawal(b, ref):
            out["milk_withdrawal"].append({
                **card(b), "drug": t.drug, "diagnosis": t.diagnosis, "treated": t.date.isoformat(),
                "until": t.withdrawal_until.isoformat(), "days_left": (t.withdrawal_until - ref).days + 1,
                "vet": t.vet,
            })
        if a.sex != "F":
            continue
        last_calv = last_calving_before(b, ref)
        preg = open_pregnancy(b, ref)
        # УЗИ на стельность
        for ins in b.inseminations:
            if ins.preg_result is None and (not last_calv or ins.date > last_calv.date):
                days = (ref - ins.date).days
                if PREG_CHECK_FROM <= days <= PREG_CHECK_OVERDUE:
                    out["preg_check"].append({**card(b), "inseminated": ins.date.isoformat(), "days": days,
                                              "overdue": days > PREG_CHECK_TO})
        if preg:
            exp = preg.date + timedelta(days=GESTATION_DAYS)
            to_calving = (exp - ref).days
            if -14 <= to_calving <= 30:
                out["expected_calving"].append({**card(b), "expected": exp.isoformat(), "days": to_calving})
            dry_off = exp - timedelta(days=DRY_OFF_BEFORE_CALVING)
            if last_calv and a.group not in ("Сухостой", "Родильное") and (dry_off - ref).days <= 14:
                out["dry_off"].append({**card(b), "dry_off": dry_off.isoformat(), "expected": exp.isoformat(),
                                       "days": (dry_off - ref).days})
        elif last_calv:
            since = [i for i in b.inseminations if i.date > last_calv.date]
            open_days = (ref - last_calv.date).days
            if not since and open_days > OPEN_DAYS_ALERT and a.group not in ("Сухостой", "Родильное"):
                out["open_cows"].append({**card(b), "calved": last_calv.date.isoformat(), "open_days": open_days})
        elif not b.inseminations and (age_days(b, ref) or 0) > HEIFER_BREEDING_AGE_DAYS:
            out["heifers_to_breed"].append({**card(b), "age_months": round((age_days(b, ref) or 0) / 30.4)})
        for sig in milk_signals(b, snap):
            out["health_signals"].append({**card(b), **sig})

    for key, sort_key in (("milk_withdrawal", "until"), ("preg_check", "inseminated"),
                          ("expected_calving", "expected"), ("dry_off", "dry_off"),
                          ("open_cows", "open_days"), ("heifers_to_breed", "age_months")):
        out[key].sort(key=lambda x, k=sort_key: x[k], reverse=key in ("open_cows", "heifers_to_breed"))
    return {"ref_date": ref.isoformat(), **out}


TASK_META = {
    "milk_withdrawal": {"title": "Молоко не сдавать — ожидание после лечения", "roles": ["operator", "vet", "manager", "zootech"]},
    "preg_check": {"title": "УЗИ на стельность", "roles": ["vet", "zootech", "manager"]},
    "expected_calving": {"title": "Ожидаемые отёлы (±30 дн.)", "roles": ["zootech", "operator", "vet", "manager"]},
    "dry_off": {"title": "Запуск (перевод в сухостой)", "roles": ["zootech", "manager"]},
    "open_cows": {"title": f"Не осеменены > {OPEN_DAYS_ALERT} дн. после отёла", "roles": ["zootech", "manager"]},
    "heifers_to_breed": {"title": "Ремонтные тёлки старше 16 мес. без осеменения", "roles": ["zootech", "manager"]},
    "health_signals": {"title": "Сигналы по удою и качеству молока", "roles": ["vet", "zootech", "manager", "operator"]},
}


# --------------------------------------------------------------- картина по стаду


def overview(snap: Snapshot) -> dict:
    ref = snap.ref_date
    groups: dict[str, dict] = {}
    states = Counter()
    gap_types = Counter()
    incomplete = 0
    active = 0
    withdrawal = 0
    for b in snap.bundles.values():
        a = b.animal
        if a.status != "active":
            continue
        active += 1
        g = a.group or "Не указана"
        row = groups.setdefault(g, {"group": g, "category": GROUPS.get(g, "—"), "count": 0, "females": 0,
                                    "incomplete": 0, "withdrawal": 0, "milk_sum": 0.0, "milk_n": 0,
                                    "scc_high": 0, "states": Counter()})
        row["count"] += 1
        row["females"] += a.sex == "F"
        st = physiological_state(b, ref)
        states[st["label"]] += 1
        row["states"][st["label"]] += 1
        comp = completeness(b, snap)
        if not comp["complete"]:
            incomplete += 1
            row["incomplete"] += 1
            for gcode in {gp["code"] for gp in comp["gaps"] if gp["severity"] in ("critical", "major")}:
                gap_types[gcode] += 1
        if active_withdrawal(b, ref):
            withdrawal += 1
            row["withdrawal"] += 1
        if b.milk and (ref - b.milk[-1].date).days <= 45:
            t = b.milk[-1]
            if t.milk_kg:
                row["milk_sum"] += t.milk_kg
                row["milk_n"] += 1
            if t.scc and t.scc > SCC_ALERT:
                row["scc_high"] += 1
    order = {g: i for i, g in enumerate(GROUP_ORDER)}
    group_rows = []
    for row in sorted(groups.values(), key=lambda r: order.get(r["group"], 99)):
        row["avg_milk"] = round(row["milk_sum"] / row["milk_n"], 1) if row["milk_n"] else None
        row["states"] = dict(row["states"].most_common())
        del row["milk_sum"], row["milk_n"]
        group_rows.append(row)

    # Динамика: средний удой и число коров на контрольную дойку (последние 18 дат)
    by_date: dict[date, list[float]] = defaultdict(list)
    for b in snap.bundles.values():
        for t in b.milk:
            if t.milk_kg:
                by_date[t.date].append(t.milk_kg)
    trend = [{"date": d.isoformat(), "cows": len(v), "avg_milk": round(sum(v) / len(v), 1)}
             for d, v in sorted(by_date.items())[-18:]]

    disposals_year = Counter()
    for b in snap.bundles.values():
        for d in b.disposals:
            if (ref - d.date).days <= 365:
                disposals_year[d.reason or d.kind] += 1

    diag_year = Counter()
    for b in snap.bundles.values():
        for t in b.treatments:
            if (ref - t.date).days <= 365:
                diag_year[DIAGNOSIS_GROUP.get(t.diagnosis, "Прочее")] += 1

    return {
        "ref_date": ref.isoformat(),
        "active": active,
        "incomplete": incomplete,
        "milk_withdrawal": withdrawal,
        "groups": group_rows,
        "states": dict(states.most_common()),
        "gap_types": dict(gap_types.most_common()),
        "trend": trend,
        "disposals_last_year": dict(disposals_year.most_common(8)),
        "diagnoses_last_year": dict(diag_year.most_common()),
    }


GAP_LABELS = {
    "no_inj": "Нет ИНЖ",
    "no_birth": "Нет даты рождения",
    "not_in_registry": "Нет в реестре",
    "no_dam": "Не указана мать",
    "no_sire": "Не указан отец",
    "no_country_no": "Нет номера страны происхождения",
    "no_group": "Неизвестна группа",
    "status_unknown": "Статус не подтверждён",
    "no_milk_test": "Пропущены контрольные дойки",
    "no_preg_check": "Нет результата УЗИ",
    "calving_without_insemination": "Отёл без записи об осеменении",
    "no_tb": "Нет исследования на туберкулёз",
    "no_brucellosis": "Нет исследования на бруцеллёз",
    "issue_missing_inj": "Перенос: в реестре не указан ИНЖ",
    "issue_duplicate_inj": "Перенос: один ИНЖ у двух животных",
    "issue_bad_inj": "Перенос: некорректный ИНЖ",
    "issue_inj_mismatch": "Перенос: ИНЖ в акте и реестре различаются",
    "issue_status_conflict": "Перенос: статус в реестре противоречит акту",
    "issue_unknown_dam": "Перенос: мать не найдена",
    "issue_unknown_bull": "Перенос: бык не найден в справочнике",
    "issue_reconstructed_from_disposal": "Перенос: восстановлено по акту выбытия",
}
