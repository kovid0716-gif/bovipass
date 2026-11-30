"""AI-сводка паспорта для специалиста.

Если задан ключ Claude API — языковая модель пишет краткую сводку строго по
фактам паспорта (передаются только факты, без персональных данных сотрудников).
Без ключа работает детерминированная сводка по правилам — интерфейс явно
показывает, каким способом получен текст.
"""
from __future__ import annotations

import json
import logging

from ..config import settings

log = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "Ты помощник зоотехника и ветврача молочного комплекса. По фактам из цифрового паспорта коровы "
    "напиши сводку на русском языке: 4–6 коротких предложений, затем список «На что обратить внимание» "
    "(до 4 пунктов). Используй только переданные факты, ничего не придумывай и не ставь диагнозов; "
    "если данных не хватает — так и скажи. Без приветствий и заголовков первого уровня."
)


def _facts(p: dict) -> dict:
    a = p["animal"]
    facts: dict = {
        "животное": {k: a.get(k) for k in ("inv_no", "inj", "name", "sex_label", "breed", "birth_date", "status_label",
                                           "group", "origin")},
        "состояние": a.get("state"),
        "дата_отсчёта": p.get("ref_date"),
        "полнота_истории": {"балл": p["completeness"]["score"],
                            "пробелы": [g["text"] for g in p["completeness"]["gaps"]][:10]},
        "ожидание_по_молоку": p.get("withdrawal"),
        "сигналы": [s["text"] for s in p.get("signals", [])],
    }
    if "lactations" in p:
        facts["лактации"] = [{k: lac[k] for k in ("no", "calving_date", "yield_to_date_kg", "peak_kg", "avg_fat",
                                                   "avg_protein")} | {"последняя_дойка": lac["tests"][-1] if lac["tests"] else None}
                             for lac in p["lactations"][:4]]
    if "inseminations" in p:
        facts["осеменения_последние"] = [{"date": i["date"], "result": i["preg_result"]} for i in p["inseminations"][:6]]
    if "calvings" in p:
        facts["отёлы"] = [{"date": c["date"], "ease": c["ease"], "retained_placenta": c["retained_placenta"],
                           "calf_died": c["calf_died"]} for c in p["calvings"][:6]]
    if "treatments" in p:
        facts["лечения"] = [{"date": t["date"], "diagnosis": t["diagnosis"], "drug": t["drug"]} for t in p["treatments"][:12]]
    if "health_status" in p:
        facts["последние_ветмероприятия"] = p["health_status"]
    return facts


def rule_based_summary(p: dict) -> str:
    a = p["animal"]
    parts = [f"{a.get('name') or 'Без клички'}, инв. № {a.get('inv_no')}, {a.get('breed') or 'порода не указана'}, "
             f"статус: {a.get('status_label')}{', группа ' + a['group'] if a.get('group') else ''}."]
    st = a.get("state") or {}
    if st.get("label"):
        parts.append(f"Состояние: {st['label']}" + (f", ожидаемый отёл {st['expected_calving']}" if st.get("expected_calving") else "") + ".")
    lacs = p.get("lactations") or []
    if lacs:
        last = lacs[0]
        parts.append(f"Лактаций: {len(lacs)}; текущая/последняя — № {last['no']} с {last['calving_date']}, "
                     f"надоено ≈{last['yield_to_date_kg'] or '—'} кг, пик {last['peak_kg'] or '—'} кг.")
    tr = p.get("treatments") or []
    if tr:
        diag: dict[str, int] = {}
        for t in tr:
            diag[t["diagnosis"]] = diag.get(t["diagnosis"], 0) + 1
        parts.append("Лечения: " + ", ".join(f"{k} ×{v}" for k, v in diag.items()) + ".")
    attention = []
    for w in p.get("withdrawal") or []:
        attention.append(f"молоко не сдавать до {w['until']} ({w['drug']})")
    attention += [s["text"] for s in p.get("signals") or []]
    for h in p.get("health_status") or []:
        if h.get("result") == "positive":
            attention.append(f"положительный результат: {h['title']} ({h['date']})")
    gaps = [g["text"] for g in p["completeness"]["gaps"] if g["severity"] in ("critical", "major")]
    attention += gaps[:3]
    text = " ".join(parts)
    if attention:
        text += "\n\nНа что обратить внимание:\n" + "\n".join(f"• {x}" for x in attention[:6])
    return text


def summarize(passport: dict) -> dict:
    if not settings.ai_enabled:
        return {"text": rule_based_summary(passport), "engine": "rules",
                "note": "Ключ Claude API не задан — сводка собрана по правилам."}
    try:
        import anthropic

        client = anthropic.Anthropic(timeout=60.0, max_retries=2)
        response = client.beta.messages.create(
            model=settings.anthropic_model,
            max_tokens=2000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "low"},
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": "Факты паспорта (JSON):\n" + json.dumps(_facts(passport), ensure_ascii=False)}],
        )
        if response.stop_reason == "refusal":
            raise RuntimeError("модель отказалась отвечать")
        text = "".join(b.text for b in response.content if b.type == "text").strip()
        if not text:
            raise RuntimeError("пустой ответ")
        return {"text": text, "engine": "claude", "model": response.model,
                "note": "Сводка сгенерирована языковой моделью по фактам паспорта. Проверяйте важные решения по данным."}
    except Exception as exc:  # сеть, лимиты, ключ — паспорт должен работать всегда
        log.warning("AI summary failed: %s", exc)
        return {"text": rule_based_summary(passport), "engine": "rules",
                "note": f"Claude API недоступен ({type(exc).__name__}) — показана сводка по правилам."}
