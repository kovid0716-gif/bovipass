from datetime import date

import pytest
from sqlalchemy import func, select

from app import models as m
from tests.conftest import REAL_DATASET


def animal(session, **kw):
    return session.scalars(select(m.Animal).filter_by(**kw)).one()


def test_every_row_accounted_for(loaded_db):
    sheets = loaded_db.stats["sheets"]
    for name, st in sheets.items():
        assert st["read"] == st["loaded"] + st["rejected"], name
    assert loaded_db.status == "done"


def test_reused_inventory_number_split_into_two_animals(session):
    old = animal(session, inj="KZT136722239")
    new = animal(session, inj="KZT149966462")
    assert old.inv_no == new.inv_no == 1027
    assert old.status == "culled" and old.exit_date == date(2023, 9, 1)
    assert new.status == "active"
    # события 2023 года ушли старой корове, перевод 2025 года — новой тёлке
    assert session.scalar(select(func.count()).select_from(m.Calving).where(m.Calving.animal_id == old.id)) == 1
    assert session.scalar(select(func.count()).select_from(m.Movement).where(m.Movement.animal_id == new.id)) == 1
    # мать новой тёлки — корова, носившая номер 1001 на дату рождения
    assert new.dam_id == animal(session, inj="KZT198581599").id


def test_inj_formats_normalized(session):
    assert animal(session, inv_no=1001).inj == "KZT198581599"
    assert animal(session, inv_no=1002).inj == "KZT143738613"


def test_calf_missing_from_registry_is_reconstructed_and_gets_inj_from_disposal(session):
    calf = animal(session, inv_no=1289)
    assert calf.source == "reconstructed"
    assert calf.inj == "KZT121942873"
    assert calf.status == "sold"
    assert calf.dam_id == animal(session, inv_no=1001).id


def test_name_only_vet_record_matched_by_evidence(session):
    t = session.scalars(select(m.Treatment).where(m.Treatment.animal_ref_raw == "Зорька")).one()
    cow = animal(session, inv_no=1001).id
    assert t.animal_id == cow
    review = session.scalars(select(m.MatchReview).where(m.MatchReview.entity_id == t.id)).one()
    # статус может стать confirmed, если API-тест уже подтвердил сверку
    assert review.status in ("auto", "confirmed")
    assert review.suggested_animal_id == cow and review.confidence > 0.9


def test_withdrawal_period_computed(session):
    t = session.scalars(select(m.Treatment).where(m.Treatment.diagnosis == "Мастит клинический")).one()
    # курс 4 дня + 5 дней ожидания: последний «запретный» день = 29.10 + 3 + 5
    assert t.withdrawal_until == date(2026, 11, 6)


def test_quality_issues_logged(session):
    codes = set(session.scalars(select(m.DataIssue.code)))
    assert "positive_test" in codes
    assert "calf_no_inv" not in codes  # телёнок не выжил — номер не нужен


def test_milk_comma_decimal_and_lactation(session):
    t = session.scalars(select(m.MilkTest).where(m.MilkTest.milk_kg == 33.1)).one()
    assert t.lactation_no == 1


@pytest.mark.skipif(not REAL_DATASET.exists(), reason="датасет заказчика не входит в репозиторий")
def test_real_dataset_imports_without_losses(tmp_path):
    """Полный прогон на файле заказчика (data/case1.xlsx)."""
    from sqlalchemy.orm import sessionmaker

    from app.db import Base, make_engine
    from app.etl.loader import run_import

    engine = make_engine(f"sqlite:///{(tmp_path / 'real.db').as_posix()}")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as s:
        run = run_import(s, REAL_DATASET, REAL_DATASET.name)
        total_read = sum(st["read"] for st in run.stats["sheets"].values())
        total_rejected = sum(st["rejected"] for st in run.stats["sheets"].values())
        assert total_read > 80_000
        assert total_rejected == 0
        ev = run.stats["matching_evaluation"]
        assert ev["auto_accepted_precision"] >= 0.95
        # инв. № 1027 носили два животных
        assert s.scalar(select(func.count()).select_from(m.Animal).where(m.Animal.inv_no == 1027)) == 2
