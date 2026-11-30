from datetime import date, datetime

import pytest

from app.etl import normalize as n
from app.etl.loader import BullMatcher
from app.models import Bull


@pytest.mark.parametrize("raw,expected", [
    (datetime(2022, 6, 7), date(2022, 6, 7)),
    ("08.06.2022", date(2022, 6, 8)),
    ("01.07.22", date(2022, 7, 1)),
    ("02/08/2022", date(2022, 8, 2)),  # дд/мм/гггг, как в журналах комплекса
    ("2026-10-15", date(2026, 10, 15)),
    ("31.02.2022", None),
    ("вчера", None),
    (None, None),
])
def test_parse_date(raw, expected):
    assert n.parse_date(raw) == expected


@pytest.mark.parametrize("raw,expected", [
    ("KZT146509510", "KZT146509510"),
    ("kzt143738613", "KZT143738613"),
    ("KZ T1 98581599", "KZT198581599"),
    ("T149966462", "KZT149966462"),
    ("KZT12345", None),
    (None, None),
])
def test_norm_inj(raw, expected):
    assert n.norm_inj(raw) == expected


def test_breed_group_status_sex():
    assert n.norm_breed("голшт.") == n.norm_breed("Голштино-фризская") == "Голштинская"
    assert n.norm_breed("ч/п") == n.norm_breed("Черно-пестрая") == n.norm_breed("Чёрно-пёстрая")
    assert n.norm_group("дойн.1") == n.norm_group("Дойная гр. 1") == "Дойное 1"
    assert n.norm_group("Тёлки 6-12 мес.") == "Телки 6-12 мес"
    assert n.norm_group("Сухостойные") == "Сухостой"
    assert n.norm_status("продана") == n.norm_status("продан") == "sold"
    assert n.norm_status("выбракована") == "culled"
    assert n.norm_sex("т") == n.norm_sex("тёлочка") == "F"
    assert n.norm_sex("б") == "M"


def test_numbers_and_refs():
    assert n.parse_number("24,3") == 24.3
    assert n.parse_number(31.0) == 31.0
    assert n.parse_animal_ref(1034.0) == n.AnimalRef(1034, None)
    assert n.parse_animal_ref("1234 Ромашка") == n.AnimalRef(1234, "Ромашка")
    assert n.parse_animal_ref("Berta") == n.AnimalRef(None, "Berta")


def test_diagnosis_and_tests():
    assert n.norm_diagnosis("мастит кл.") == n.norm_diagnosis("Мастит (з/л четв.)") == "Мастит клинический"
    assert n.norm_diagnosis("эндометрит острый") == "Эндометрит"
    assert n.norm_test_result("отр.") == n.norm_test_result("отрицательно") == n.norm_test_result("-") == "negative"
    assert n.norm_test_result("пол.") == "positive"
    assert n.norm_test_result(None) is None
    assert n.norm_vet_procedure("Исследование на бруцеллёз")[0] == "brucellosis"


def test_calving_note():
    assert n.parse_calving_note("двойня, телёнок не выжил") == {"twins": True, "calf_died": True, "retained_placenta": False}
    assert n.parse_calving_note("задерж. последа")["retained_placenta"]


def test_bull_matcher_variants():
    bulls = [Bull(id=1, code="KZ-HO-0502", name="Қыран"), Bull(id=2, code="276HO00961", name="Gerold"),
             Bull(id=3, code="011HO15017", name="Bolero")]
    bm = BullMatcher(bulls)
    assert bm.match("Қыран KZ-HO-0502") == (1, "code")
    assert bm.match("ҚЫРАН") == (1, "name")
    assert bm.match("Кыран") == (1, "name")  # без казахских букв
    assert bm.match("Gerold (276HO00961)") == (2, "code")
    assert bm.match("011HO15017") == (3, "code")
    assert bm.match("Bolero 276HO00961")[1] == "conflict"
    assert bm.match("Неизвестный") == (None, "none")
