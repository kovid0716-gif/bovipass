"""Нормализация «грязных» значений из таблиц служб комплекса.

Каждая функция чистая (без БД) и покрыта тестами: так правила переноса
можно проверить и расширить при подключении нового хозяйства.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime

# ---------------------------------------------------------------- даты

_DATE_PATTERNS = (
    (re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{4})$"), "dmy"),
    (re.compile(r"^(\d{1,2})\.(\d{1,2})\.(\d{2})$"), "dmy2"),
    (re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$"), "dmy"),
    (re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$"), "ymd"),
)


def parse_date(value: object) -> date | None:
    """Excel-дата, `дд.мм.гггг`, `дд.мм.гг`, `дд/мм/гггг` или ISO → date."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for pattern, kind in _DATE_PATTERNS:
        m = pattern.match(text)
        if not m:
            continue
        a, b, c = (int(x) for x in m.groups())
        try:
            if kind == "ymd":
                return date(a, b, c)
            year = 2000 + c if kind == "dmy2" else c
            return date(year, b, a)
        except ValueError:
            return None
    return None


def is_text_date(value: object) -> bool:
    return isinstance(value, str) and parse_date(value) is not None


# ---------------------------------------------------------------- идентификаторы


def norm_inj(value: object) -> str | None:
    """ИНЖ в каноническом виде `KZT` + 9 цифр.

    Встречается: `KZT146509510`, `kzt143738613`, `KZ T1 98581599`, `T149966462`.
    """
    if value is None:
        return None
    digits = re.sub(r"\D", "", str(value))
    if len(digits) != 9:
        return None
    return f"KZT{digits}"


def norm_inv(value: object) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(str(value).replace(",", ".")))
    except ValueError:
        return None


@dataclass(frozen=True)
class AnimalRef:
    """Ссылка на животное в свободной форме (ветжурнал): номер, кличка или оба."""

    inv: int | None
    name: str | None


def parse_animal_ref(value: object) -> AnimalRef:
    if value is None:
        return AnimalRef(None, None)
    if isinstance(value, (int, float)):
        return AnimalRef(int(value), None)
    text = str(value).strip()
    m = re.match(r"^(\d+)\s+(.+)$", text)
    if m:
        return AnimalRef(int(m.group(1)), m.group(2).strip())
    if text.isdigit():
        return AnimalRef(int(text), None)
    return AnimalRef(None, text)


# ---------------------------------------------------------------- справочные значения

_KAZ_TRANSLIT = str.maketrans({"қ": "к", "ұ": "у", "ү": "у", "ң": "н", "ә": "а", "ғ": "г", "ө": "о", "һ": "х", "і": "и", "ё": "е"})


def fold(text: str | None) -> str:
    """Ключ для сравнения строк: нижний регистр, казахские буквы → русские, без пунктуации."""
    if not text:
        return ""
    t = text.lower().translate(_KAZ_TRANSLIT)
    return re.sub(r"[^a-zа-я0-9]+", " ", t).strip()


BREEDS = {
    "голштинская": "Голштинская",
    "голшт": "Голштинская",
    "голштино фризская": "Голштинская",
    "черно пестрая": "Чёрно-пёстрая",
    "ч п": "Чёрно-пёстрая",
    "черно пестр": "Чёрно-пёстрая",
    "ангус x голшт": "Помесь ангус × голштин",
    "помесь ангус": "Помесь ангус × голштин",
    "помесь": "Помесь",
}


def norm_breed(value: object) -> str | None:
    if not value:
        return None
    return BREEDS.get(fold(str(value)), str(value).strip())


# Канонические группы и их физиологический смысл
GROUPS: dict[str, str] = {
    "Профилакторий": "Телята",
    "Телята до 3 мес": "Телята",
    "Телки 3-6 мес": "Ремонтный молодняк",
    "Телки 6-12 мес": "Ремонтный молодняк",
    "Телки случного возраста": "Ремонтный молодняк",
    "Нетели": "Нетели",
    "Сухостой": "Сухостой",
    "Родильное": "Сухостой",
    "Новотельные": "Дойное стадо",
    "Раздой": "Дойное стадо",
    "Дойное 1": "Дойное стадо",
    "Дойное 2": "Дойное стадо",
    "Госпиталь": "Госпиталь / карантин",
    "Карантин": "Госпиталь / карантин",
}
GROUP_ORDER = list(GROUPS)
_GROUP_ALIASES = {
    "дойная гр 1": "Дойное 1",
    "дойн 1": "Дойное 1",
    "дойная гр 2": "Дойное 2",
    "сухостойные": "Сухостой",
    "телки 6 12 мес": "Телки 6-12 мес",
}
_GROUP_BY_FOLD = {fold(g): g for g in GROUPS} | _GROUP_ALIASES


def norm_group(value: object) -> str | None:
    if not value:
        return None
    return _GROUP_BY_FOLD.get(fold(str(value)), str(value).strip())


STATUS_LABELS = {
    "active": "в стаде",
    "sold": "продано",
    "culled": "выбраковано",
    "dead": "пало",
    "disposed": "выбыло",
}
_STATUS = {
    "в стаде": "active",
    "продан": "sold",
    "продана": "sold",
    "выбыл": "disposed",
    "выбыла": "disposed",
    "выбракована": "culled",
    "выбракован": "culled",
    "погибла": "dead",
    "погиб": "dead",
}


def norm_status(value: object) -> str:
    return _STATUS.get(str(value or "").strip().lower(), "active")


def norm_sex(value: object) -> str | None:
    v = fold(str(value or ""))
    if v in {"т", "телка", "телочка", "тел", "f"}:
        return "F"
    if v in {"б", "бычок", "бык", "m"}:
        return "M"
    return None


_EASE = {"легкий": "easy", "с помощью": "assisted", "тяжелый": "difficult"}


def norm_ease(value: object) -> str | None:
    return _EASE.get(fold(str(value or "")))


def parse_calving_note(value: object) -> dict[str, bool]:
    t = fold(str(value or ""))
    return {
        "twins": "двойня" in t,
        "calf_died": "не выжил" in t,
        "retained_placenta": "последа" in t,
    }


def parse_number(value: object) -> float | None:
    """Число из ячейки: поддерживает десятичную запятую (`24,3`)."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(str(value).strip().replace(" ", "").replace(",", "."))
    except ValueError:
        return None


def is_comma_decimal(value: object) -> bool:
    return isinstance(value, str) and "," in value


_DIAG = [
    ("мастит", "Мастит клинический"),
    ("эндометрит", "Эндометрит"),
    ("кетоз", "Кетоз"),
    ("задержание последа", "Задержание последа"),
    ("прерывание стельности", "Прерывание стельности"),
    ("гипокальциемия", "Гипокальциемия"),
    ("родильный парез", "Родильный парез"),
    ("мортелларо", "Болезнь Мортелларо"),
    ("пододерматит", "Пододерматит"),
    ("ламинит", "Ламинит"),
    ("язва подошвы", "Язва подошвы"),
    ("хромота", "Хромота"),
]
DIAGNOSIS_GROUP = {
    "Мастит клинический": "Вымя",
    "Эндометрит": "Послеродовые",
    "Задержание последа": "Послеродовые",
    "Гипокальциемия": "Обмен веществ",
    "Родильный парез": "Обмен веществ",
    "Кетоз": "Обмен веществ",
    "Прерывание стельности": "Воспроизводство",
    "Болезнь Мортелларо": "Копыта и конечности",
    "Пододерматит": "Копыта и конечности",
    "Ламинит": "Копыта и конечности",
    "Язва подошвы": "Копыта и конечности",
    "Хромота": "Копыта и конечности",
}


def norm_diagnosis(value: object) -> str:
    t = fold(str(value or ""))
    for key, canon in _DIAG:
        if key in t:
            return canon
    return str(value or "Не указан").strip().capitalize()


VET_PROCEDURES = {
    "туберкулинизация": ("tb", "Туберкулинизация", True),
    "исследование на бруцеллез": ("brucellosis", "Исследование на бруцеллёз", True),
    "исследование на лейкоз": ("leukosis", "Исследование на лейкоз", True),
    "вакцинация против ящура": ("fmd", "Вакцинация против ящура", False),
    "вакцинация против сибирской язвы": ("anthrax", "Вакцинация против сибирской язвы", False),
    "вакцинация против ирт вд пг 3": ("resp", "Вакцинация против ИРТ, ВД, ПГ-3", False),
}


def norm_vet_procedure(value: object) -> tuple[str, str, bool]:
    key = fold(str(value or ""))
    return VET_PROCEDURES.get(key, ("other", str(value or "").strip(), False))


def norm_test_result(value: object) -> str | None:
    """Результат исследования. В актах «-» ставится только у исследований и означает «отрицательно»."""
    if value is None:
        return None
    if str(value).strip() in {"-", "–"}:
        return "negative"
    t = fold(str(value))
    if not t:
        return None
    if t.startswith("отр"):
        return "negative"
    if t.startswith("пол"):
        return "positive"
    return None


_DISPOSAL = {
    "продажа": "sale",
    "продажа на племя": "sale_breeding",
    "выбраковка продажа": "cull",
    "вынужденная выбраковка": "forced_cull",
    "гибель": "death",
}
DISPOSAL_LABELS = {
    "sale": "Продажа",
    "sale_breeding": "Продажа на племя",
    "cull": "Выбраковка (продажа)",
    "forced_cull": "Вынужденная выбраковка",
    "death": "Гибель",
}
DISPOSAL_TO_STATUS = {
    "sale": "sold",
    "sale_breeding": "sold",
    "cull": "culled",
    "forced_cull": "culled",
    "death": "dead",
}


def norm_disposal(value: object) -> str:
    return _DISPOSAL.get(fold(str(value or "")), "sale")


def norm_preg_result(value: object) -> str | None:
    t = fold(str(value or ""))
    if t.startswith("стельн"):
        return "pregnant"
    if t.startswith("ялов"):
        return "open"
    return None
