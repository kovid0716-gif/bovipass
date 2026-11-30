"""Перенос девяти таблиц служб комплекса в единую модель паспорта.

Порядок важен: сначала строится реестр животных и индекс инвентарных номеров,
затем события, которые могут восстановить отсутствующих в реестре животных
(отёлы → телята, выбытие), и в конце — ветжурнал, где для записей «только
кличка» нужен контекст всех остальных служб.

Принцип: ни одна строка не теряется молча. Каждая строка либо загружена
(возможно, с исправлением формата), либо отклонена с записью в журнал качества.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, BinaryIO

import openpyxl
from rapidfuzz import fuzz, process
from sqlalchemy import delete, insert
from sqlalchemy.orm import Session

from .. import models as m
from . import normalize as n
from .matching import AnimalContext, EvidenceMatcher, InvIndex

SHEETS = {
    "registry": "Реестр",
    "inseminations": "Осеменения",
    "calvings": "Отёлы",
    "milk": "Контрольные дойки",
    "treatments": "Ветжурнал",
    "procedures": "Ветмероприятия",
    "movements": "Перемещения",
    "disposals": "Выбытие",
    "bulls": "Быки",
}

# Ожидаемые колонки (по названию, порядок может отличаться)
COLUMNS = {
    "registry": {
        "inv": "Инв. №", "inj": "ИНЖ", "name": "Кличка", "sex": "Пол", "breed": "Порода",
        "birth": "Дата рождения", "dam": "Мать", "sire": "Отец", "origin": "Происхождение",
        "country_no": "Номер страны происхождения", "arrival": "Дата поступления",
        "group": "Группа", "status": "Статус", "note": "Примечание",
    },
    "inseminations": {
        "date": "Дата", "inv": "Инв. №", "bull": "Бык", "sexed": "Семя с заданным полом",
        "tech": "Техник", "heat": "Как выявили готовность", "us_date": "Дата УЗИ", "us_result": "Результат УЗИ",
    },
    "calvings": {
        "date": "Дата отёла", "inv": "Инв. № коровы", "lact": "№ лактации", "ease": "Ход отёла",
        "calf_sex": "Пол телёнка", "calf_weight": "Вес телёнка, кг", "calf_inv": "Инв. № телёнка",
        "note": "Примечание",
    },
    "milk": {
        "inv": "Animal ID", "date": "Test date", "milk": "Milk (kg)", "fat": "Fat (%)",
        "protein": "Protein (%)", "scc": "SCC (x1000/ml)", "dim": "DIM",
    },
    "treatments": {
        "date": "Дата", "animal": "Животное", "diagnosis": "Диагноз", "drug": "Препарат", "dose": "Доза",
        "route": "Способ введения", "course": "Курс, дн.", "withdrawal": "Ожидание по молоку, дн.", "vet": "Ветврач",
    },
    "procedures": {
        "date": "Дата", "inj": "ИНЖ", "event": "Мероприятие", "drug": "Препарат / метод",
        "batch": "Серия", "result": "Результат",
    },
    "movements": {"date": "Дата", "inv": "Инв. №", "from": "Откуда", "to": "Куда", "reason": "Основание"},
    "disposals": {
        "date": "Дата", "inj": "ИНЖ", "inv": "Инв. №", "kind": "Вид выбытия", "reason": "Причина",
        "weight": "Живой вес, кг", "act": "Акт №",
    },
    "bulls": {"code": "Код", "name": "Кличка", "breed": "Порода", "supplier": "Поставщик", "country": "Страна"},
}


# ------------------------------------------------------------------ чтение Excel


@dataclass
class Row:
    sheet: str
    no: int  # номер строки в Excel (1 — заголовок)
    data: dict[str, Any]

    def __getitem__(self, key: str) -> Any:
        return self.data.get(key)

    def raw(self) -> dict[str, Any]:
        return {k: (v.isoformat() if isinstance(v, (date, datetime)) else v) for k, v in self.data.items()}


class Workbook:
    def __init__(self, source: str | Path | BinaryIO) -> None:
        self.wb = openpyxl.load_workbook(source, read_only=True, data_only=True)

    def rows(self, key: str) -> tuple[list[Row], list[str]]:
        """Строки листа как словари по ожидаемым колонкам + список недостающих колонок."""
        title = SHEETS[key]
        if title not in self.wb.sheetnames:
            return [], [f"лист «{title}» отсутствует"]
        ws = self.wb[title]
        it = ws.iter_rows(values_only=True)
        header = next(it, None) or ()
        folded = {n.fold(str(h)): i for i, h in enumerate(header) if h is not None}
        idx, missing = {}, []
        for field_key, col in COLUMNS[key].items():
            i = folded.get(n.fold(col))
            if i is None:
                missing.append(col)
            idx[field_key] = i
        out = []
        for no, values in enumerate(it, start=2):
            if not values or all(v is None for v in values):
                continue
            data = {k: (values[i] if i is not None and i < len(values) else None) for k, i in idx.items()}
            out.append(Row(title, no, data))
        return out, missing


# ------------------------------------------------------------------ справочник быков

BULL_CODE_RE = re.compile(r"(\d{3}HO\d{5}|KZ-[A-Z]{2}-\d{4})", re.IGNORECASE)


class BullMatcher:
    def __init__(self, bulls: list[m.Bull]) -> None:
        self.by_code = {b.code.upper(): b.id for b in bulls}
        self.by_name = {n.fold(b.name): b.id for b in bulls}

    def match(self, raw: object) -> tuple[int | None, str]:
        """→ (bull_id, способ: code | name | fuzzy | none | conflict)."""
        if not raw:
            return None, "none"
        text = str(raw).strip()
        code_m = BULL_CODE_RE.search(text)
        code_id = self.by_code.get(code_m.group(1).upper()) if code_m else None
        name_part = n.fold(BULL_CODE_RE.sub("", text))
        name_id = self.by_name.get(name_part) if name_part else None
        if name_part and name_id is None and self.by_name:
            best = process.extractOne(name_part, list(self.by_name), scorer=fuzz.ratio)
            if best and best[1] >= 85:
                name_id = self.by_name[best[0]]
        if code_id and name_id and code_id != name_id:
            return code_id, "conflict"
        if code_id:
            return code_id, "code"
        if name_id:
            return name_id, "name"
        return None, "none"


# ------------------------------------------------------------------ импорт


@dataclass
class SheetStats:
    read: int = 0
    loaded: int = 0
    rejected: int = 0
    fixes: Counter = field(default_factory=Counter)

    def as_dict(self) -> dict:
        return {"read": self.read, "loaded": self.loaded, "rejected": self.rejected, "fixes": dict(self.fixes)}


class Importer:
    def __init__(self, session: Session, run: m.ImportRun) -> None:
        self.s = session
        self.run = run
        self.stats: dict[str, SheetStats] = defaultdict(SheetStats)
        self.issues: list[dict] = []
        self.inv = InvIndex()
        self.animals: dict[int, m.Animal] = {}
        self.by_inj: dict[str, int] = {}
        self.registry_status: dict[int, str] = {}
        self.disposed: set[int] = set()
        self.calvings_by_cow: dict[int, list[date]] = defaultdict(list)
        self.hospital_moves: dict[int, list[date]] = defaultdict(list)
        self.milk_by_cow: dict[int, list[tuple[date, float | None]]] = defaultdict(list)
        self.preg_confirmed: dict[int, list[date]] = defaultdict(list)
        self.last_move: dict[int, tuple[date, str | None]] = {}
        self.match_eval: dict | None = None

    # -------------------------------------------------------------- утилиты

    def issue(self, row: Row | None, severity: str, code: str, message: str, animal_id: int | None = None,
              sheet: str | None = None) -> None:
        self.issues.append({
            "run_id": self.run.id,
            "sheet": sheet or (row.sheet if row else "—"),
            "row": row.no if row else None,
            "severity": severity,
            "code": code,
            "message": message,
            "animal_id": animal_id,
            "raw": row.raw() if row else None,
            "status": "open",
        })

    def date_of(self, row: Row, key: str, st: SheetStats, required: bool = True) -> date | None:
        value = row[key]
        d = n.parse_date(value)
        if d is None and required:
            self.issue(row, "error", "bad_date", f"Не удалось распознать дату «{value}»")
        elif n.is_text_date(value):
            st.fixes["дата из текста приведена к формату"] += 1
        return d

    def start_of(self, a: m.Animal) -> date | None:
        return a.arrival_date or a.birth_date

    def new_animal(self, **kw) -> m.Animal:
        a = m.Animal(**kw)
        self.s.add(a)
        self.s.flush()
        self.animals[a.id] = a
        if a.inj:
            self.by_inj[a.inj] = a.id
        if a.inv_no is not None:
            self.inv.add(a.inv_no, self.start_of(a), a.id)
        return a

    def resolve_inv(self, row: Row, inv: int | None, on: date | None, st: SheetStats, what: str) -> int | None:
        aid = self.inv.resolve(inv, on)
        if aid is None:
            if inv is not None and self.inv.holders(inv):
                self.issue(row, "error", "event_before_birth",
                           f"{what}: на {on:%d.%m.%Y} номер {inv} ещё не был присвоен ни одному животному")
            else:
                self.issue(row, "error", "unknown_animal", f"{what}: животное с инв. № {inv} не найдено")
            st.rejected += 1
            return None
        holders = self.inv.holders(inv) if inv is not None else []
        if len(holders) > 1:
            st.fixes["номер переиспользован — животное определено по дате"] += 1
        a = self.animals[aid]
        if a.exit_date and on and on > a.exit_date + timedelta(days=1):
            self.issue(row, "warning", "event_after_exit",
                       f"{what} {on:%d.%m.%Y} после выбытия животного ({a.exit_date:%d.%m.%Y})", aid)
        return aid

    # -------------------------------------------------------------- шаги

    def load_bulls(self, wb: Workbook) -> BullMatcher:
        rows, _ = wb.rows("bulls")
        st = self.stats[SHEETS["bulls"]]
        bulls = []
        for r in rows:
            st.read += 1
            if not r["code"]:
                st.rejected += 1
                self.issue(r, "error", "bull_no_code", "У быка не указан код")
                continue
            b = m.Bull(code=str(r["code"]).strip().upper(), name=str(r["name"] or "").strip(),
                       breed=r["breed"], supplier=r["supplier"], country=r["country"])
            self.s.add(b)
            bulls.append(b)
            st.loaded += 1
        self.s.flush()
        return BullMatcher(bulls)

    def load_registry(self, wb: Workbook, bulls: BullMatcher) -> list[tuple[m.Animal, Row]]:
        rows, missing = wb.rows("registry")
        st = self.stats[SHEETS["registry"]]
        for col in missing:
            self.issue(None, "error", "missing_column", f"В реестре нет колонки «{col}»", sheet=SHEETS["registry"])
        created = []
        for r in rows:
            st.read += 1
            inv = n.norm_inv(r["inv"])
            inj = n.norm_inj(r["inj"])
            if r["inj"] and inj and inj != str(r["inj"]).strip():
                st.fixes["ИНЖ приведён к формату KZT#########"] += 1
            if r["inj"] and not inj:
                self.issue(r, "error", "bad_inj", f"Некорректный ИНЖ «{r['inj']}»")
            if inj and inj in self.by_inj:
                other = self.animals[self.by_inj[inj]]
                self.issue(r, "error", "duplicate_inj",
                           f"ИНЖ {inj} уже присвоен животному инв. № {other.inv_no} — нужна проверка бирки")
                inj = None
            breed = n.norm_breed(r["breed"])
            if r["breed"] and breed != r["breed"]:
                st.fixes["порода приведена к справочнику"] += 1
            group = n.norm_group(r["group"])
            if r["group"] and group != r["group"]:
                st.fixes["группа приведена к справочнику"] += 1
            status = n.norm_status(r["status"])
            sire_id, how = bulls.match(r["sire"])
            if r["sire"] and how in ("name", "code") and str(r["sire"]).strip().upper() not in bulls.by_code:
                st.fixes["отец сопоставлен со справочником быков"] += 1
            birth = self.date_of(r, "birth", st, required=False)
            a = self.new_animal(
                inj=inj, inv_no=inv, name=(str(r["name"]).strip() if r["name"] else None),
                sex=n.norm_sex(r["sex"]) or "U", breed=breed, birth_date=birth,
                sire_id=sire_id, sire_raw=(str(r["sire"]) if r["sire"] else None),
                dam_raw=(str(r["dam"]).removesuffix(".0") if r["dam"] else None),
                origin=r["origin"], origin_country_no=r["country_no"],
                arrival_date=self.date_of(r, "arrival", st, required=False),
                group=group if status == "active" else None, status=status,
                note=r["note"], source="registry", source_row=r.no,
            )
            self.registry_status[a.id] = status
            if not r["inj"]:
                self.issue(r, "error", "missing_inj", "Не указан ИНЖ (ушная бирка)", a.id)
            if r["note"]:
                self.issue(r, "warning", "registry_note", f"Пометка в реестре: «{r['note']}»", a.id)
            if r["sire"] and how == "none":
                self.issue(r, "warning", "unknown_bull", f"Бык «{r['sire']}» не найден в справочнике", a.id)
            if how == "conflict":
                self.issue(r, "warning", "bull_conflict", f"Код и кличка быка «{r['sire']}» указывают на разных быков", a.id)
            if birth is None:
                self.issue(r, "warning", "missing_birth", "Не указана дата рождения", a.id)
            created.append((a, r))
            st.loaded += 1
        return created

    def load_calvings(self, wb: Workbook) -> None:
        rows, _ = wb.rows("calvings")
        st = self.stats[SHEETS["calvings"]]
        seen: set[tuple] = set()
        batch = []
        for r in rows:
            st.read += 1
            d = self.date_of(r, "date", st)
            if d is None:
                st.rejected += 1
                continue
            cow = self.resolve_inv(r, n.norm_inv(r["inv"]), d, st, "Отёл")
            if cow is None:
                continue
            key = (cow, d, r["calf_inv"])
            if key in seen:
                self.issue(r, "info", "duplicate_row", "Повтор строки — пропущена", cow)
                st.rejected += 1
                continue
            seen.add(key)
            notes = n.parse_calving_note(r["note"])
            calf_sex = n.norm_sex(r["calf_sex"])
            if r["calf_sex"] in ("т", "б"):
                st.fixes["пол телёнка развёрнут из сокращения"] += 1
            lact = n.norm_inv(r["lact"])
            if lact == 0:
                self.issue(r, "warning", "lactation_zero", "Номер лактации 0 — вероятно, ошибка ввода", cow)
            calf_inv = n.norm_inv(r["calf_inv"])
            calf_id = None
            if calf_inv is not None:
                calf_id = self._find_or_create_calf(r, calf_inv, d, calf_sex, cow, notes["calf_died"], st)
            elif not notes["calf_died"]:
                self.issue(r, "info", "calf_no_inv", "Телёнку не присвоен инвентарный номер", cow)
            if r["calf_weight"] is None and not notes["calf_died"]:
                st.fixes["вес телёнка не указан"] += 1
            self.calvings_by_cow[cow].append(d)
            batch.append(dict(
                animal_id=cow, date=d, lactation_no=lact, ease=n.norm_ease(r["ease"]), calf_sex=calf_sex,
                calf_weight=n.parse_number(r["calf_weight"]), calf_inv=calf_inv, calf_id=calf_id,
                note=r["note"], source_sheet=r.sheet, source_row=r.no, **notes,
            ))
            st.loaded += 1
        if batch:
            self.s.execute(insert(m.Calving), batch)

    def _find_or_create_calf(self, r: Row, calf_inv: int, born: date, sex: str | None, dam: int,
                             died: bool, st: SheetStats) -> int:
        for _start, aid in self.inv.holders(calf_inv):
            a = self.animals[aid]
            if a.birth_date and abs((a.birth_date - born).days) <= 3:
                if a.dam_id is None:
                    a.dam_id = dam
                return aid
        st.fixes["телёнок восстановлен по журналу отёлов (нет в реестре)"] += 1
        dam_a = self.animals[dam]
        calf = self.new_animal(
            inv_no=calf_inv, sex=sex or "U", birth_date=born, dam_id=dam, breed=dam_a.breed,
            origin="собственного воспроизводства", status="dead" if died else "unknown",
            exit_date=born if died else None, source="reconstructed",
        )
        return calf.id

    def load_disposals(self, wb: Workbook) -> None:
        rows, _ = wb.rows("disposals")
        st = self.stats[SHEETS["disposals"]]
        batch = []
        for r in rows:
            st.read += 1
            d = self.date_of(r, "date", st)
            if d is None:
                st.rejected += 1
                continue
            inj = n.norm_inj(r["inj"])
            if r["inj"] and inj and inj != str(r["inj"]).strip():
                st.fixes["ИНЖ приведён к формату KZT#########"] += 1
            inv = n.norm_inv(r["inv"])
            aid = self.by_inj.get(inj) if inj else None
            if aid is None:
                aid = self.inv.resolve(inv, d)
                if aid is not None and inj:
                    a = self.animals[aid]
                    if a.inj is None:
                        a.inj = inj
                        self.by_inj[inj] = aid
                        st.fixes["ИНЖ восстановлен из акта выбытия"] += 1
                    elif a.inj != inj:
                        self.issue(r, "error", "inj_mismatch",
                                   f"ИНЖ в акте ({inj}) не совпадает с реестром ({a.inj}) для инв. № {inv}", aid)
            elif inv is not None and self.animals[aid].inv_no != inv:
                self.issue(r, "warning", "inv_mismatch",
                           f"В акте инв. № {inv}, в реестре — {self.animals[aid].inv_no}", aid)
            if aid is None:
                a = self.new_animal(inj=inj, inv_no=inv, sex="U", status="unknown", source="reconstructed")
                aid = a.id
                st.fixes["животное восстановлено по акту выбытия (нет в реестре)"] += 1
                self.issue(r, "warning", "reconstructed_from_disposal",
                           "Животного нет в реестре и журнале отёлов — карточка создана по акту выбытия", aid)
            a = self.animals[aid]
            kind = n.norm_disposal(r["kind"])
            if aid in self.disposed:
                self.issue(r, "error", "double_disposal", "Повторный акт выбытия для одного животного", aid)
            self.disposed.add(aid)
            a.exit_date = d
            a.status = n.DISPOSAL_TO_STATUS[kind]
            a.group = None
            if self.registry_status.get(aid) == "active":
                self.issue(r, "error", "status_conflict",
                           "В реестре животное числится «в стаде», но есть акт выбытия — статус исправлен по акту", aid)
            batch.append(dict(
                animal_id=aid, date=d, kind=kind, kind_raw=r["kind"], reason=r["reason"],
                live_weight=n.parse_number(r["weight"]), act_no=(str(r["act"]) if r["act"] else None),
                source_sheet=r.sheet, source_row=r.no,
            ))
            st.loaded += 1
        if batch:
            self.s.execute(insert(m.Disposal), batch)

    def link_parents(self, registry: list[tuple[m.Animal, Row]]) -> None:
        st = self.stats[SHEETS["registry"]]
        for a, r in registry:
            raw = r["dam"]
            if raw is None or a.dam_id is not None:
                continue
            dam_id = None
            if isinstance(raw, str) and n.norm_inj(raw):
                dam_id = self.by_inj.get(n.norm_inj(raw))
                st.fixes["мать указана ИНЖ — сопоставлена"] += 1 if dam_id else 0
            else:
                dam_id = self.inv.resolve(n.norm_inv(raw), a.birth_date)
            if dam_id is None or dam_id == a.id:
                self.issue(r, "warning", "unknown_dam", f"Мать «{raw}» не найдена", a.id)
                continue
            a.dam_id = dam_id

    def load_movements(self, wb: Workbook) -> None:
        rows, _ = wb.rows("movements")
        st = self.stats[SHEETS["movements"]]
        batch = []
        for r in rows:
            st.read += 1
            d = self.date_of(r, "date", st)
            if d is None:
                st.rejected += 1
                continue
            aid = self.resolve_inv(r, n.norm_inv(r["inv"]), d, st, "Перемещение")
            if aid is None:
                continue
            fg, tg = n.norm_group(r["from"]), n.norm_group(r["to"])
            if (r["from"] and fg != r["from"]) or (r["to"] and tg != r["to"]):
                st.fixes["группа приведена к справочнику"] += 1
            if tg == "Госпиталь":
                self.hospital_moves[aid].append(d)
            prev = self.last_move.get(aid)
            if prev is None or d >= prev[0]:
                self.last_move[aid] = (d, tg)
            batch.append(dict(animal_id=aid, date=d, from_group=fg, to_group=tg, reason=r["reason"],
                              source_sheet=r.sheet, source_row=r.no))
            st.loaded += 1
        if batch:
            self.s.execute(insert(m.Movement), batch)

    def load_inseminations(self, wb: Workbook, bulls: BullMatcher) -> None:
        rows, _ = wb.rows("inseminations")
        st = self.stats[SHEETS["inseminations"]]
        batch = []
        for r in rows:
            st.read += 1
            d = self.date_of(r, "date", st)
            if d is None:
                st.rejected += 1
                continue
            aid = self.resolve_inv(r, n.norm_inv(r["inv"]), d, st, "Осеменение")
            if aid is None:
                continue
            bull_id, how = bulls.match(r["bull"])
            if how in ("name", "code") and str(r["bull"]).strip().upper() not in bulls.by_code:
                st.fixes["бык сопоставлен со справочником"] += 1
            if how == "none":
                self.issue(r, "warning", "unknown_bull", f"Бык «{r['bull']}» не найден в справочнике", aid)
            res = n.norm_preg_result(r["us_result"])
            if res == "pregnant":
                self.preg_confirmed[aid].append(d)
            batch.append(dict(
                animal_id=aid, date=d, bull_id=bull_id, bull_raw=r["bull"], sexed_semen=bool(r["sexed"]),
                technician=r["tech"], heat_detection=r["heat"],
                preg_check_date=self.date_of(r, "us_date", st, required=False), preg_result=res,
                source_sheet=r.sheet, source_row=r.no,
            ))
            st.loaded += 1
        if batch:
            self.s.execute(insert(m.Insemination), batch)

    def load_milk(self, wb: Workbook) -> None:
        rows, _ = wb.rows("milk")
        st = self.stats[SHEETS["milk"]]
        calv_sorted = {k: sorted(v) for k, v in self.calvings_by_cow.items()}
        batch = []
        dim_mismatch = 0
        for r in rows:
            st.read += 1
            d = self.date_of(r, "date", st)
            if d is None:
                st.rejected += 1
                continue
            aid = self.resolve_inv(r, n.norm_inv(r["inv"]), d, st, "Контрольная дойка")
            if aid is None:
                continue
            if n.is_comma_decimal(r["milk"]):
                st.fixes["удой с десятичной запятой"] += 1
            milk = n.parse_number(r["milk"])
            scc = n.parse_number(r["scc"])
            dim = n.norm_inv(r["dim"])
            if r["fat"] is None:
                st.fixes["нет данных лаборатории (жир/белок/SCC)"] += 1
            prior = [c for c in calv_sorted.get(aid, []) if c <= d]
            lact = len(prior) if prior else None
            if prior and dim is not None and abs((d - prior[-1]).days - dim) > 5:
                dim_mismatch += 1
                if dim_mismatch <= 200:
                    self.issue(r, "warning", "dim_mismatch",
                               f"DIM={dim}, а по журналу отёлов — {(d - prior[-1]).days} дн.", aid)
            if not prior:
                self.issue(r, "warning", "milk_without_calving", "Контрольная дойка без зарегистрированного отёла", aid)
            self.milk_by_cow[aid].append((d, scc))
            batch.append(dict(animal_id=aid, date=d, milk_kg=milk, fat_pct=n.parse_number(r["fat"]),
                              protein_pct=n.parse_number(r["protein"]), scc=scc, dim=dim, lactation_no=lact,
                              source_sheet=r.sheet, source_row=r.no))
            st.loaded += 1
        if dim_mismatch > 200:
            self.issue(None, "warning", "dim_mismatch",
                       f"Ещё {dim_mismatch - 200} расхождений DIM с журналом отёлов", sheet=SHEETS["milk"])
        for i in range(0, len(batch), 5000):
            self.s.execute(insert(m.MilkTest), batch[i:i + 5000])

    def load_procedures(self, wb: Workbook) -> None:
        rows, _ = wb.rows("procedures")
        st = self.stats[SHEETS["procedures"]]
        batch = []
        for r in rows:
            st.read += 1
            d = self.date_of(r, "date", st)
            if d is None:
                st.rejected += 1
                continue
            inj = n.norm_inj(r["inj"])
            if r["inj"] and inj and inj != str(r["inj"]).strip():
                st.fixes["ИНЖ приведён к формату KZT#########"] += 1
            aid = self.by_inj.get(inj) if inj else None
            if aid is None:
                st.rejected += 1
                self.issue(r, "error", "unknown_inj", f"Животное с ИНЖ {inj or r['inj']} не найдено ни в одной таблице")
                continue
            kind, title, is_test = n.norm_vet_procedure(r["event"])
            result = n.norm_test_result(r["result"]) if is_test else None
            if is_test and r["result"] not in (None, "отр.", "пол."):
                st.fixes["результат исследования приведён к справочнику"] += 1
            if result == "positive":
                self.issue(r, "warning", "positive_test",
                           f"Положительный результат: {title} ({d:%d.%m.%Y}) — нужно решение ветврача", aid)
            batch.append(dict(animal_id=aid, date=d, kind=kind, title=title, is_test=is_test, drug=r["drug"],
                              batch=r["batch"], result=result, result_raw=r["result"],
                              source_sheet=r.sheet, source_row=r.no))
            st.loaded += 1
        for i in range(0, len(batch), 5000):
            self.s.execute(insert(m.VetProcedure), batch[i:i + 5000])

    def _contexts(self) -> list[AnimalContext]:
        return [
            AnimalContext(
                animal_id=a.id, name_key=n.fold(a.name), sex=a.sex, birth=a.birth_date,
                start=self.start_of(a), exit=a.exit_date, calvings=self.calvings_by_cow.get(a.id, []),
                hospital_moves=self.hospital_moves.get(a.id, []), milk_tests=self.milk_by_cow.get(a.id, []),
                pregnant_confirmed=self.preg_confirmed.get(a.id, []),
            )
            for a in self.animals.values()
        ]

    def load_treatments(self, wb: Workbook) -> None:
        rows, _ = wb.rows("treatments")
        st = self.stats[SHEETS["treatments"]]
        matcher = EvidenceMatcher(self._contexts())
        pending_reviews = []
        eval_total = eval_auto = eval_auto_correct = eval_top1 = 0
        for r in rows:
            st.read += 1
            d = self.date_of(r, "date", st)
            if d is None:
                st.rejected += 1
                continue
            ref = n.parse_animal_ref(r["animal"])
            diagnosis = n.norm_diagnosis(r["diagnosis"])
            if diagnosis != r["diagnosis"]:
                st.fixes["диагноз приведён к справочнику"] += 1
            aid, method, conf, match = None, "inv", 1.0, None
            if ref.inv is not None:
                aid = self.resolve_inv(r, ref.inv, d, st, "Лечение")
                if aid is None:
                    continue
                a = self.animals[aid]
                if ref.name and n.fold(ref.name) != n.fold(a.name):
                    self.issue(r, "warning", "name_mismatch",
                               f"В ветжурнале «{r['animal']}», а в реестре у инв. № {ref.inv} кличка «{a.name}»", aid)
                # Самопроверка сопоставителя: прячем номер и смотрим, угадает ли он по кличке
                if a.name:
                    res = matcher.match(a.name, d, diagnosis)
                    eval_total += 1
                    if res.best and res.best.animal_id == aid:
                        eval_top1 += 1
                    if res.auto_accept:
                        eval_auto += 1
                        eval_auto_correct += int(res.best.animal_id == aid)
            elif ref.name:
                match = matcher.match(ref.name, d, diagnosis)
                method, conf = "evidence", match.confidence
                st.fixes["животное определено по кличке и свидетельствам"] += 1
                if match.auto_accept:
                    aid = match.best.animal_id
            else:
                self.issue(r, "error", "no_animal_ref", "Не указано животное")
                st.rejected += 1
                continue
            withdrawal = n.norm_inv(r["withdrawal"]) or 0
            course = n.norm_inv(r["course"]) or 1
            until = d + timedelta(days=course - 1 + withdrawal) if withdrawal > 0 else None
            t = m.Treatment(
                animal_id=aid, animal_ref_raw=str(r["animal"]), date=d, diagnosis=diagnosis,
                diagnosis_raw=r["diagnosis"], drug=r["drug"], dose=r["dose"], route=r["route"], course_days=course,
                milk_withdrawal_days=withdrawal, withdrawal_until=until, vet=r["vet"], match_method=method,
                match_confidence=conf, source_sheet=r.sheet, source_row=r.no,
            )
            self.s.add(t)
            if match is not None:
                pending_reviews.append((t, r, match))
            st.loaded += 1
        self.s.flush()
        for t, r, match in pending_reviews:
            self.s.add(m.MatchReview(
                run_id=self.run.id, sheet=r.sheet, row=r.no, entity="treatment", entity_id=t.id,
                raw_ref=str(r["animal"]),
                candidates=[{"animal_id": c.animal_id, "score": c.score, "probability": c.probability,
                             "reasons": c.reasons} for c in match.candidates[:6]],
                suggested_animal_id=match.best.animal_id if match.best else None,
                confidence=match.confidence, status="auto" if match.auto_accept else "pending",
            ))
            if not match.best:
                self.issue(r, "error", "no_candidates", f"Нет подходящих животных с кличкой «{r['animal']}»")
        self.match_eval = {
            "description": "Проверка на записях ветжурнала, где номер известен: номер скрывается, "
                           "животное ищется только по кличке и свидетельствам других служб.",
            "evaluated": eval_total,
            "top1_accuracy": round(eval_top1 / eval_total, 4) if eval_total else None,
            "auto_accepted_share": round(eval_auto / eval_total, 4) if eval_total else None,
            "auto_accepted_precision": round(eval_auto_correct / eval_auto, 4) if eval_auto else None,
        }

    def finalize(self) -> None:
        # Текущая группа: реестр, иначе последнее перемещение; расхождения — в журнал
        for aid, a in self.animals.items():
            last = self.last_move.get(aid)
            if a.status not in ("active", "unknown"):
                continue
            if last and last[1]:
                if a.group and a.group != last[1]:
                    self.issue(None, "info", "group_mismatch",
                               f"В реестре группа «{a.group}», по журналу перемещений — «{last[1]}» "
                               f"(с {last[0]:%d.%m.%Y})", aid, sheet=SHEETS["registry"])
                elif not a.group:
                    a.group = last[1]
            if a.status == "active" and not a.group:
                self.issue(None, "warning", "no_group", "Животное в стаде, но группа не известна", aid,
                           sheet=SHEETS["registry"])
        for aid, status in self.registry_status.items():
            if status in ("sold", "culled", "dead", "disposed") and aid not in self.disposed:
                self.issue(None, "warning", "exit_without_act",
                           "В реестре отмечено выбытие, но акта выбытия нет", aid, sheet=SHEETS["registry"])
        for aid, a in self.animals.items():
            if a.source == "reconstructed" and a.status == "unknown":
                self.issue(None, "info", "status_unknown",
                           "Телёнок есть в журнале отёлов, но нет ни в реестре, ни в актах выбытия — статус не подтверждён",
                           aid, sheet=SHEETS["calvings"])
        # История инвентарных номеров
        assignments = []
        for inv, holders in self.inv.items():
            for i, (start, aid) in enumerate(holders):
                nxt = holders[i + 1][0] if i + 1 < len(holders) else None
                end = self.animals[aid].exit_date or (nxt - timedelta(days=1) if nxt else None)
                assignments.append(dict(animal_id=aid, inv_no=inv,
                                        valid_from=None if start == date.min else start, valid_to=end))
        if assignments:
            self.s.execute(insert(m.InvAssignment), assignments)
        for i in range(0, len(self.issues), 5000):
            self.s.execute(insert(m.DataIssue), self.issues[i:i + 5000])


def clear_herd_data(session: Session) -> None:
    """Полная перезагрузка: удаляет данные стада (пользователи, журнал аудита и статистика использования сохраняются)."""
    for model in (m.MatchReview, m.DataIssue, m.InvAssignment, m.Treatment, m.VetProcedure, m.MilkTest,
                  m.Movement, m.Insemination, m.Calving, m.Disposal):
        session.execute(delete(model))
    session.execute(m.Animal.__table__.update().values(dam_id=None))
    session.execute(delete(m.Animal))
    session.execute(delete(m.Bull))
    session.execute(m.AuditLog.__table__.update().values(animal_id=None))
    session.execute(m.UsageEvent.__table__.update().values(animal_id=None))


def run_import(session: Session, source: str | Path | BinaryIO, filename: str, user_id: int | None = None) -> m.ImportRun:
    """Загрузить файл заказчика целиком (режим первичного переноса)."""
    run = m.ImportRun(filename=filename, user_id=user_id, status="running")
    session.add(run)
    session.flush()
    try:
        clear_herd_data(session)
        wb = Workbook(source)
        imp = Importer(session, run)
        bulls = imp.load_bulls(wb)
        registry = imp.load_registry(wb, bulls)
        imp.load_calvings(wb)
        imp.load_disposals(wb)
        imp.link_parents(registry)
        imp.load_movements(wb)
        imp.load_inseminations(wb, bulls)
        imp.load_milk(wb)
        imp.load_procedures(wb)
        imp.load_treatments(wb)
        imp.finalize()
        sev = Counter(i["severity"] for i in imp.issues)
        run.stats = {
            "sheets": {k: v.as_dict() for k, v in imp.stats.items()},
            "animals": len(imp.animals),
            "animals_reconstructed": sum(1 for a in imp.animals.values() if a.source == "reconstructed"),
            "issues": dict(sev),
            "matching_evaluation": imp.match_eval,
        }
        run.status = "done"
        run.finished_at = datetime.now()
        session.add(m.AuditLog(user_id=user_id, action="import", entity="import_run", entity_id=run.id,
                               summary=f"Перенос данных из «{filename}»: {len(imp.animals)} животных",
                               payload={"issues": dict(sev)}))
        session.commit()
    except Exception:
        session.rollback()
        raise
    return run
