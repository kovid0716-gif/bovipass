"""Сопоставление записей с животными.

1. `InvIndex` — разрешение инвентарного номера с учётом даты события.
   На комплексе номера переиспользуются после выбытия, поэтому «Инв. № 1027»
   в 2022 и в 2025 году — разные животные. Владелец номера на дату D — животное
   с самой поздней датой назначения номера, не позже D.

2. `EvidenceMatcher` — вероятностное сопоставление записи ветжурнала, где
   животное указано только кличкой (клички повторяются до 24 раз). Кандидаты
   оцениваются по независимым свидетельствам из других служб (перевод в
   госпиталь в тот же день, недавний отёл, лактация, стельность). Каждое
   свидетельство объяснимо и показывается специалисту в очереди сверки.
"""
from __future__ import annotations

import math
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from rapidfuzz import fuzz

from .normalize import fold

# ------------------------------------------------------------------ InvIndex

START_TOLERANCE_DAYS = 3


class InvIndex:
    def __init__(self) -> None:
        self._by_inv: dict[int, list[tuple[date, int]]] = defaultdict(list)

    def add(self, inv: int, start: date | None, animal_id: int) -> None:
        lst = self._by_inv[inv]
        lst.append((start or date.min, animal_id))
        lst.sort()

    def holders(self, inv: int) -> list[tuple[date, int]]:
        return list(self._by_inv.get(inv, []))

    def resolve(self, inv: int | None, on: date | None) -> int | None:
        """Животное, носившее номер `inv` на дату `on`."""
        if inv is None:
            return None
        lst = self._by_inv.get(inv)
        if not lst:
            return None
        if on is None:
            return lst[-1][1]
        starts = [s for s, _ in lst]
        i = bisect_right(starts, on + timedelta(days=START_TOLERANCE_DAYS))
        return lst[i - 1][1] if i else None

    def items(self):
        return self._by_inv.items()


# ------------------------------------------------------------------ EvidenceMatcher

POSTPARTUM_WINDOWS = {  # диагноз → максимальное число дней после отёла
    "Задержание последа": 3,
    "Гипокальциемия": 7,
    "Родильный парез": 7,
    "Кетоз": 60,
    "Эндометрит": 60,
}
HOOF = {"Болезнь Мортелларо", "Пододерматит", "Ламинит", "Язва подошвы", "Хромота"}


@dataclass
class AnimalContext:
    """Сведения о животном из других служб, нужные для сопоставления."""

    animal_id: int
    name_key: str
    sex: str
    birth: date | None
    start: date | None
    exit: date | None
    calvings: list[date] = field(default_factory=list)
    hospital_moves: list[date] = field(default_factory=list)
    milk_tests: list[tuple[date, float | None]] = field(default_factory=list)  # (дата, SCC)
    pregnant_confirmed: list[date] = field(default_factory=list)  # даты осеменений с итогом «стельная»

    def alive_on(self, d: date) -> bool:
        if self.start and d < self.start - timedelta(days=START_TOLERANCE_DAYS):
            return False
        return not (self.exit and d > self.exit)


@dataclass
class Candidate:
    animal_id: int
    score: float
    reasons: list[str]
    probability: float = 0.0


@dataclass
class MatchResult:
    candidates: list[Candidate]
    best: Candidate | None
    confidence: float
    auto_accept: bool


AUTO_ACCEPT_PROB = 0.8
AUTO_ACCEPT_MIN_SCORE = 2.0
# Оценка гипотезы «запись не относится ни к одному кандидату» (ошибка в кличке,
# животное не в реестре). Без неё единственный кандидат получал бы 100 % при
# любых, даже слабых, свидетельствах.
NULL_HYPOTHESIS_SCORE = 1.0


class EvidenceMatcher:
    def __init__(self, contexts: list[AnimalContext]) -> None:
        self._by_name: dict[str, list[AnimalContext]] = defaultdict(list)
        for c in contexts:
            if c.name_key:
                self._by_name[c.name_key].append(c)

    def _name_candidates(self, name: str) -> list[tuple[AnimalContext, bool]]:
        key = fold(name)
        exact = self._by_name.get(key)
        if exact:
            return [(c, True) for c in exact]
        # опечатки в кличке: нечёткое совпадение
        fuzzy: list[tuple[AnimalContext, bool]] = []
        for k, lst in self._by_name.items():
            if fuzz.ratio(k, key) >= 88:
                fuzzy.extend((c, False) for c in lst)
        return fuzzy

    @staticmethod
    def score(ctx: AnimalContext, on: date, diagnosis: str) -> tuple[float, list[str]] | None:
        """Оценка кандидата. None — кандидат невозможен (не было в стаде, не корова)."""
        if ctx.sex == "M":
            return None
        if not ctx.alive_on(on):
            return None
        if ctx.birth and (on - ctx.birth).days < 365:
            return None
        score, reasons = 0.0, []

        if any(abs((on - d).days) <= 1 for d in ctx.hospital_moves):
            score += 3.0
            reasons.append("в этот день переведена в госпиталь (журнал перемещений)")

        since_calving = [(on - d).days for d in ctx.calvings if 0 <= (on - d).days <= 305]
        last_calving = min(since_calving) if since_calving else None

        if diagnosis in POSTPARTUM_WINDOWS:
            window = POSTPARTUM_WINDOWS[diagnosis]
            if last_calving is not None and last_calving <= window:
                score += 2.5
                reasons.append(f"отёл за {last_calving} дн. до лечения — типично для диагноза")
            else:
                score -= 2.0
                reasons.append("нет отёла в характерный для диагноза срок")
        elif diagnosis == "Прерывание стельности":
            if any(0 <= (on - d).days <= 285 for d in ctx.pregnant_confirmed):
                score += 2.0
                reasons.append("стельность подтверждена УЗИ")
            else:
                score -= 1.5
                reasons.append("нет подтверждённой стельности")
        elif diagnosis == "Мастит клинический":
            near = [(abs((on - d).days), scc) for d, scc in ctx.milk_tests if abs((on - d).days) <= 45]
            if near or (last_calving is not None):
                score += 1.0
                reasons.append("корова в лактации (есть контрольные дойки рядом с датой)")
                close_scc = [scc for dd, scc in near if dd <= 35 and scc]
                if close_scc and max(close_scc) > 200:
                    score += 0.5
                    reasons.append(f"повышенные соматические клетки ({int(max(close_scc))} тыс./мл)")
            else:
                score -= 2.0
                reasons.append("не в лактации — мастит маловероятен")
        elif diagnosis in HOOF and ctx.calvings:
            score += 0.3
            reasons.append("взрослая корова")
        return score, reasons

    def match(self, name: str, on: date, diagnosis: str) -> MatchResult:
        cands: list[Candidate] = []
        for ctx, exact in self._name_candidates(name):
            res = self.score(ctx, on, diagnosis)
            if res is None:
                continue
            s, reasons = res
            if not exact:
                s -= 1.0
                reasons = ["кличка совпала неточно (возможна опечатка)", *reasons]
            cands.append(Candidate(ctx.animal_id, round(s, 2), reasons))
        if not cands:
            return MatchResult([], None, 0.0, False)
        # softmax по оценкам → вероятность того, что запись относится к кандидату
        mx = max(max(c.score for c in cands), NULL_HYPOTHESIS_SCORE)
        weights = [math.exp(c.score - mx) for c in cands]
        total = sum(weights) + math.exp(NULL_HYPOTHESIS_SCORE - mx)
        for c, w in zip(cands, weights):
            c.probability = round(w / total, 3)
        cands.sort(key=lambda c: c.probability, reverse=True)
        best = cands[0]
        auto = best.probability >= AUTO_ACCEPT_PROB and best.score >= AUTO_ACCEPT_MIN_SCORE
        return MatchResult(cands, best, best.probability, auto)
