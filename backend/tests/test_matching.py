from datetime import date

from app.etl.matching import AnimalContext, EvidenceMatcher, InvIndex


def test_inv_index_resolves_reused_number_by_date():
    idx = InvIndex()
    idx.add(1027, date(2022, 3, 13), animal_id=1)   # импортная корова
    idx.add(1027, date(2025, 5, 10), animal_id=2)   # тёлка, получившая номер после выбытия
    assert idx.resolve(1027, date(2023, 1, 1)) == 1
    assert idx.resolve(1027, date(2025, 6, 1)) == 2
    assert idx.resolve(1027, date(2025, 5, 8)) == 2  # допуск 3 дня на запись рождения
    assert idx.resolve(1027, date(2021, 1, 1)) is None
    assert idx.resolve(9999, date(2023, 1, 1)) is None


def _ctx(aid, **kw):
    base = dict(animal_id=aid, name_key="зорька", sex="F", birth=date(2020, 1, 1), start=date(2022, 1, 1), exit=None)
    base.update(kw)
    return AnimalContext(**base)


def test_matcher_prefers_cow_with_supporting_evidence():
    with_calving = _ctx(1, calvings=[date(2023, 3, 15)], hospital_moves=[date(2023, 3, 17)])
    heifer = _ctx(2)
    res = EvidenceMatcher([with_calving, heifer]).match("Зорька", date(2023, 3, 17), "Эндометрит")
    assert res.best.animal_id == 1
    assert res.auto_accept
    assert any("госпиталь" in r for r in res.best.reasons)


def test_matcher_excludes_impossible_candidates():
    gone = _ctx(1, exit=date(2022, 12, 31))
    bull = _ctx(2, sex="M")
    calf = _ctx(3, birth=date(2023, 1, 1))
    ok = _ctx(4)
    res = EvidenceMatcher([gone, bull, calf, ok]).match("Зорька", date(2023, 6, 1), "Хромота")
    assert [c.animal_id for c in res.candidates] == [4]


def test_matcher_sends_ambiguous_case_to_review():
    a, b = _ctx(1, calvings=[date(2023, 1, 1)]), _ctx(2, calvings=[date(2023, 1, 5)])
    res = EvidenceMatcher([a, b]).match("Зорька", date(2023, 5, 1), "Ламинит")
    assert not res.auto_accept
    assert len(res.candidates) == 2


def test_matcher_tolerates_typo_in_name():
    res = EvidenceMatcher([_ctx(1, calvings=[date(2023, 3, 15)])]).match("Зорка", date(2023, 3, 16), "Задержание последа")
    assert res.best.animal_id == 1
    assert "неточно" in res.best.reasons[0]
