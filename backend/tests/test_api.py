from sqlalchemy import select

from app import models as m
from tests.conftest import token_for


def _id(session, inv):
    return session.scalars(select(m.Animal.id).where(m.Animal.inv_no == inv, m.Animal.status == "active")).first()


def test_login_and_meta(client):
    assert client.post("/api/auth/login", json={"login": "vet", "password": "wrong"}).status_code == 401
    assert client.get("/api/meta").status_code == 401
    meta = client.get("/api/meta", headers=token_for(client, "vet")).json()
    assert meta["user"]["role"] == "vet"
    assert "treatment" in meta["edit"] and "insemination" not in meta["edit"]


def test_passport_contains_full_history(client, session):
    p = client.get(f"/api/animals/{_id(session, 1001)}", headers=token_for(client, "zootech")).json()
    assert p["animal"]["inj"] == "KZT198581599"
    assert p["inseminations"] and p["calvings"] and p["lactations"] and p["treatments"]
    assert p["lactations"][0]["yield_to_date_kg"] > 0
    assert p["origin"]["offspring"]  # потомство
    types = {e["type"] for e in p["timeline"]}
    assert {"insemination", "calving", "treatment", "movement"} <= types


def test_operator_sees_only_own_sections(client, session):
    p = client.get(f"/api/animals/{_id(session, 1002)}", headers=token_for(client, "operator")).json()
    assert "treatments" not in p and "inseminations" not in p
    assert p["withdrawal"]  # но видит, что молоко сдавать нельзя
    assert all(e["title"] == "Лечение (ветслужба)" for e in p["timeline"] if e["type"] == "treatment")


def test_role_restrictions_on_writes(client, session):
    aid = _id(session, 1001)
    body = {"date": "2026-10-30", "diagnosis": "Хромота", "drug": "Флунекс", "course_days": 3, "milk_withdrawal_days": 2}
    assert client.post(f"/api/animals/{aid}/events/treatment", json=body,
                       headers=token_for(client, "operator")).status_code == 403
    r = client.post(f"/api/animals/{aid}/events/treatment", json=body, headers=token_for(client, "vet"))
    assert r.status_code == 200, r.text
    p = client.get(f"/api/animals/{aid}", headers=token_for(client, "vet")).json()
    assert any(w["until"] == "2026-11-03" for w in p["withdrawal"])
    assert p["audit"][0]["role"] == "vet"


def test_domain_validation(client, session):
    aid = _id(session, 1027)  # тёлка 2025 г.р.
    h = token_for(client, "zootech")
    r = client.post(f"/api/animals/{aid}/events/insemination", json={"date": "2025-09-01"}, headers=h)
    assert r.status_code == 409 and "молод" in r.json()["detail"]
    r = client.post(f"/api/animals/{aid}/events/movement", json={"date": "2026-10-30", "to_group": "Марс"}, headers=h)
    assert r.status_code == 422
    r = client.post(f"/api/animals/{aid}/events/movement", json={"date": "2099-01-01", "to_group": "Нетели"}, headers=h)
    assert r.status_code == 422


def test_calving_registers_calf(client, session):
    aid = _id(session, 1001)
    h = token_for(client, "zootech")
    r = client.post(f"/api/animals/{aid}/events/calving",
                    json={"date": "2026-10-30", "calf_sex": "F", "calf_inv": 3600, "calf_weight": 36}, headers=h)
    assert r.status_code == 200, r.text
    calf = session.scalars(select(m.Animal).where(m.Animal.inv_no == 3600)).one()
    assert calf.dam_id == aid and calf.group == "Профилакторий"
    # номер уже занят — второй раз нельзя
    r = client.post(f"/api/animals/{_id(session, 1002)}/events/calving",
                    json={"date": "2026-10-30", "calf_inv": 3600}, headers=h)
    assert r.status_code == 409


def test_herd_overview_and_tasks(client):
    h = token_for(client, "manager")
    o = client.get("/api/herd/overview", headers=h).json()
    assert o["active"] >= 3 and o["groups"]
    t = client.get("/api/tasks", headers=token_for(client, "operator")).json()
    wd = next(x for x in t["lists"] if x["key"] == "milk_withdrawal")
    assert wd["mine"] and wd["items"]


def test_list_filters(client):
    h = token_for(client, "zootech")
    r = client.get("/api/animals", params={"q": "зорька"}, headers=h).json()
    assert r["total"] == 2
    r = client.get("/api/animals", params={"withdrawal": True}, headers=h).json()
    assert r["total"] >= 1
    assert client.get("/api/animals/lookup", params={"q": "KZ T1 98581599"}, headers=h).json()[0]["inv_no"] == 1001


def test_review_queue_and_resolution(client, session):
    h = token_for(client, "vet")
    data = client.get("/api/reviews", params={"status": "auto"}, headers=h).json()
    item = data["items"][0]
    other = client.post(f"/api/reviews/{item['id']}", json={"animal_id": 999999}, headers=h)
    assert other.status_code == 422
    assert client.post(f"/api/reviews/{item['id']}", json={"animal_id": item["candidates"][0]["animal_id"]},
                       headers=token_for(client, "operator")).status_code == 403
    ok = client.post(f"/api/reviews/{item['id']}", json={"animal_id": item["candidates"][0]["animal_id"]}, headers=h)
    assert ok.status_code == 200


def test_certificate_and_public_verification(client, session):
    h = token_for(client, "vet")
    c = client.get(f"/api/animals/{_id(session, 1002)}/certificate", headers=h).json()
    assert any(x["result"] == "positive" for x in c["health_status"])
    v = c["verify"]
    assert client.get("/api/public/verify", params=v).json()["valid"]
    assert client.get("/api/public/verify", params={**v, "sig": "0" * 24}).status_code == 404
    assert client.get(f"/api/animals/{_id(session, 1002)}/certificate",
                      headers=token_for(client, "operator")).status_code == 403


def test_ai_summary_falls_back_to_rules_without_key(client, session):
    r = client.post(f"/api/animals/{_id(session, 1002)}/ai-summary", headers=token_for(client, "vet")).json()
    assert r["engine"] == "rules" and "Зорька" in r["text"]


def test_quality_endpoint_and_import_permissions(client, workbook_path):
    q = client.get("/api/quality", headers=token_for(client, "manager")).json()
    assert q["run"]["status"] == "done" and q["summary"]
    with open(workbook_path, "rb") as f:
        r = client.post("/api/imports", files={"file": ("x.xlsx", f)}, headers=token_for(client, "vet"))
    assert r.status_code == 403


def test_ai_summary_usage_is_tracked_with_feedback(client, session):
    aid = _id(session, 1002)
    vet, mgr = token_for(client, "vet"), token_for(client, "manager")
    before = client.get("/api/usage/ai", headers=mgr).json()["total_opens"]
    r = client.post(f"/api/animals/{aid}/ai-summary", headers=vet).json()
    assert r["usage_id"]
    # оценить можно только свою сводку
    assert client.post(f"/api/usage/{r['usage_id']}/feedback", json={"useful": True}, headers=mgr).status_code == 404
    assert client.post(f"/api/usage/{r['usage_id']}/feedback", json={"useful": True}, headers=vet).status_code == 200
    stats = client.get("/api/usage/ai", headers=mgr).json()
    assert stats["total_opens"] == before + 1
    assert stats["by_role"]["vet"]["useful"] >= 1 and stats["useful_share"] is not None
    assert client.get("/api/usage/ai", headers=token_for(client, "operator")).status_code == 403


def test_demo_role_switch_without_password(client):
    r = client.post("/api/auth/demo/vet")
    assert r.status_code == 200
    meta = client.get("/api/meta", headers={"Authorization": f"Bearer {r.json()['token']}"}).json()
    assert meta["user"]["role"] == "vet"
    assert client.post("/api/auth/demo/admin").status_code == 404


def test_demo_role_switch_disabled_outside_demo(client, monkeypatch):
    from dataclasses import replace

    from app import main

    monkeypatch.setattr(main, "settings", replace(main.settings, demo_users=False))
    assert client.post("/api/auth/demo/vet").status_code == 404
    assert client.get("/api/demo-accounts").json() == []
