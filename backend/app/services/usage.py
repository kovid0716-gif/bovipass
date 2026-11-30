"""Учёт использования AI-сводки и отзывов специалистов."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import models as m


def record_summary(session: Session, user: m.User, animal_id: int, engine: str) -> int:
    ev = m.UsageEvent(user_id=user.id, role=user.role, kind="ai_summary", animal_id=animal_id, engine=engine)
    session.add(ev)
    session.commit()
    return ev.id


def set_feedback(session: Session, user: m.User, event_id: int, useful: bool) -> m.UsageEvent | None:
    ev = session.get(m.UsageEvent, event_id)
    if ev is None or ev.user_id != user.id or ev.kind != "ai_summary":
        return None
    ev.feedback = "useful" if useful else "not_useful"
    ev.feedback_at = datetime.now()
    session.commit()
    return ev


def ai_stats(session: Session, days: int = 30) -> dict:
    since = datetime.now() - timedelta(days=days)
    rows = session.scalars(select(m.UsageEvent).where(m.UsageEvent.kind == "ai_summary")).all()
    recent = [r for r in rows if r.ts and r.ts >= since]
    users = {r.user_id: r for r in rows}
    names = {u.id: (u.full_name, u.role) for u in session.scalars(select(m.User).where(m.User.id.in_(users)))} if users else {}
    by_role: dict[str, dict] = defaultdict(lambda: {"opens": 0, "useful": 0, "not_useful": 0})
    by_user: dict[int, dict] = defaultdict(lambda: {"opens": 0, "useful": 0, "not_useful": 0})
    for r in rows:
        for bucket in (by_role[r.role or "—"], by_user[r.user_id or 0]):
            bucket["opens"] += 1
            if r.feedback:
                bucket[r.feedback] += 1
    rated = [r for r in rows if r.feedback]
    per_day = Counter(r.ts.date().isoformat() for r in recent)
    return {
        "total_opens": len(rows),
        "opens_last_days": len(recent),
        "days": days,
        "distinct_users": len(users),
        "rated": len(rated),
        "useful_share": round(sum(r.feedback == "useful" for r in rated) / len(rated), 3) if rated else None,
        "by_engine": dict(Counter(r.engine or "—" for r in rows)),
        "by_role": dict(by_role),
        "by_user": [{"user": names.get(uid, ("—", None))[0], "role": names.get(uid, ("—", None))[1], **v}
                    for uid, v in sorted(by_user.items(), key=lambda kv: -kv[1]["opens"])],
        "per_day": [{"date": d, "opens": n} for d, n in sorted(per_day.items())],
    }
