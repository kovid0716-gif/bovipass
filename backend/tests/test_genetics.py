from sqlalchemy import select

from app import models as m
from app.services import genetics
from app.services.snapshot import get_snapshot, invalidate
from tests.conftest import token_for


def _bull(session, code):
    return session.scalars(select(m.Bull).where(m.Bull.code == code)).one()


def _active(session, inv):
    return session.scalars(select(m.Animal).where(m.Animal.inv_no == inv, m.Animal.status == "active")).one()


def test_father_daughter_mating_is_25_percent(session):
    invalidate()
    snap = get_snapshot(session)
    heifer = _active(session, 1027)  # отец — Bolero, мать — 1001
    coef, paths = genetics.inbreeding(snap, heifer.id, _bull(session, "011HO15017").id)
    assert coef == 0.25 and paths == ["отец"]
    unrelated, _ = genetics.inbreeding(snap, heifer.id, _bull(session, "276HO00961").id)
    assert unrelated == 0


def test_advice_puts_blocked_bull_last(session):
    snap = get_snapshot(session)
    heifer = _active(session, 1027)
    adv = genetics.advise(snap, heifer.id, list(session.scalars(select(m.Bull))))
    assert adv["bulls"][-1]["code"] == "011HO15017"
    assert adv["bulls"][-1]["level"] == "block"
    assert "отец" in adv["bulls"][-1]["reasons"][0]


def test_insemination_with_own_father_requires_confirmation(client, session):
    heifer = _active(session, 1027)
    bolero = _bull(session, "011HO15017").id
    h = token_for(client, "zootech")
    body = {"date": "2026-10-30", "bull_id": bolero}
    r = client.post(f"/api/animals/{heifer.id}/events/insemination", json=body, headers=h)
    assert r.status_code == 409 and "Генетический щит" in r.json()["detail"]
    r = client.post(f"/api/animals/{heifer.id}/events/insemination", json={**body, "confirm_inbreeding": True}, headers=h)
    assert r.status_code == 200
    assert "инбридинг" in r.json()["summary"]


def test_genetics_endpoints(client, session):
    h = token_for(client, "manager")
    audit = client.get("/api/genetics/audit", headers=h).json()
    assert audit["totals"]["block"] >= 1 and audit["bulls"]
    adv = client.get(f"/api/animals/{_active(session, 1002).id}/bull-advice", headers=h).json()
    assert {b["level"] for b in adv["bulls"]} <= {"ok", "warn", "block"}
