"""Картина по стаду, календарь работ, качество данных, очередь сверки, импорт, аудит."""
from __future__ import annotations

import io
from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models as m
from ..db import get_session
from ..etl.loader import run_import
from ..etl.normalize import STATUS_LABELS
from ..security import ADMIN, current_user, require_admin
from ..services import analytics as an
from ..services import genetics, usage
from ..services.events import audit
from ..services.snapshot import get_snapshot, invalidate

router = APIRouter(prefix="/api", tags=["herd"])


@router.get("/herd/overview")
def herd_overview(user: m.User = Depends(current_user), session: Session = Depends(get_session)):
    snap = get_snapshot(session)
    data = an.overview(snap)
    data["gap_labels"] = an.GAP_LABELS
    data["pending_reviews"] = session.scalar(select(func.count()).where(m.MatchReview.status == "pending"))
    data["open_issues"] = session.scalar(select(func.count()).select_from(m.DataIssue).where(m.DataIssue.status == "open"))
    return data


@router.get("/tasks")
def herd_tasks(user: m.User = Depends(current_user), session: Session = Depends(get_session)):
    t = an.tasks(get_snapshot(session))
    lists = []
    for key, meta in an.TASK_META.items():
        lists.append({"key": key, "title": meta["title"], "mine": user.role in meta["roles"], "items": t.get(key, [])})
    lists.sort(key=lambda x: not x["mine"])
    return {"ref_date": t["ref_date"], "lists": lists}


@router.get("/genetics/audit")
def genetics_audit(user: m.User = Depends(current_user), session: Session = Depends(get_session)):
    bulls = session.scalars(select(m.Bull)).all()
    return genetics.audit(get_snapshot(session), list(bulls))


@router.get("/animals/{animal_id}/bull-advice")
def bull_advice(animal_id: int, user: m.User = Depends(current_user), session: Session = Depends(get_session)):
    snap = get_snapshot(session)
    if animal_id not in snap.bundles:
        raise HTTPException(404, "Животное не найдено")
    return genetics.advise(snap, animal_id, list(session.scalars(select(m.Bull))))


# ---------------------------------------------------------------- качество данных


@router.get("/quality")
def quality(severity: str | None = None, code: str | None = None, sheet: str | None = None,
            status: str = "open", page: int = 1, size: int = 50,
            user: m.User = Depends(current_user), session: Session = Depends(get_session)):
    run = session.scalars(select(m.ImportRun).order_by(m.ImportRun.id.desc())).first()
    summary = session.execute(
        select(m.DataIssue.severity, m.DataIssue.code, m.DataIssue.sheet, func.count())
        .where(m.DataIssue.status == status).group_by(m.DataIssue.severity, m.DataIssue.code, m.DataIssue.sheet)
    ).all()
    q = select(m.DataIssue).where(m.DataIssue.status == status)
    if severity:
        q = q.where(m.DataIssue.severity == severity)
    if code:
        q = q.where(m.DataIssue.code == code)
    if sheet:
        q = q.where(m.DataIssue.sheet == sheet)
    total = session.scalar(select(func.count()).select_from(q.subquery()))
    items = session.scalars(q.order_by(m.DataIssue.severity, m.DataIssue.id).offset((page - 1) * size).limit(size)).all()
    animals = {a.id: a for a in session.scalars(select(m.Animal).where(m.Animal.id.in_([i.animal_id for i in items if i.animal_id])))}
    return {
        "run": {"id": run.id, "filename": run.filename, "started_at": run.started_at.isoformat(timespec="seconds"),
                "finished_at": run.finished_at.isoformat(timespec="seconds") if run.finished_at else None,
                "status": run.status, "stats": run.stats} if run else None,
        "summary": [{"severity": s, "code": c, "sheet": sh, "count": n} for s, c, sh, n in summary],
        "total": total,
        "items": [{"id": i.id, "severity": i.severity, "code": i.code, "sheet": i.sheet, "row": i.row,
                   "message": i.message, "raw": i.raw, "status": i.status,
                   "animal": {"id": i.animal_id, "inv_no": animals[i.animal_id].inv_no,
                              "name": animals[i.animal_id].name} if i.animal_id in animals else None}
                  for i in items],
    }


class IssueResolve(BaseModel):
    status: str  # resolved / ignored


@router.post("/quality/{issue_id}")
def resolve_issue(issue_id: int, body: IssueResolve, user: m.User = Depends(current_user),
                  session: Session = Depends(get_session)):
    require_admin(user, "resolve_quality")
    if body.status not in ("resolved", "ignored", "open"):
        raise HTTPException(422, "Недопустимый статус")
    issue = session.get(m.DataIssue, issue_id)
    if issue is None:
        raise HTTPException(404, "Замечание не найдено")
    issue.status = body.status
    audit(session, user, "resolve", "data_issue", issue.id, issue.animal_id,
          f"Замечание «{issue.message[:120]}» → {body.status}")
    session.commit()
    invalidate()
    return {"ok": True}


# ---------------------------------------------------------------- очередь сверки


@router.get("/reviews")
def reviews(status: str = "pending", user: m.User = Depends(current_user), session: Session = Depends(get_session)):
    items = session.scalars(select(m.MatchReview).where(m.MatchReview.status == status)
                            .order_by(m.MatchReview.confidence.desc())).all()
    ids = {c["animal_id"] for r in items for c in r.candidates}
    animals = {a.id: a for a in session.scalars(select(m.Animal).where(m.Animal.id.in_(ids)))} if ids else {}
    out = []
    for r in items:
        t = session.get(m.Treatment, r.entity_id)
        out.append({
            "id": r.id, "status": r.status, "raw_ref": r.raw_ref, "sheet": r.sheet, "row": r.row,
            "confidence": r.confidence, "suggested_animal_id": r.suggested_animal_id,
            "record": {"date": t.date.isoformat(), "diagnosis": t.diagnosis, "drug": t.drug, "vet": t.vet,
                       "animal_id": t.animal_id} if t else None,
            "candidates": [{**c, "inv_no": animals[c["animal_id"]].inv_no, "inj": animals[c["animal_id"]].inj,
                            "name": animals[c["animal_id"]].name, "group": animals[c["animal_id"]].group,
                            "status_label": STATUS_LABELS.get(animals[c["animal_id"]].status)}
                           for c in r.candidates if c["animal_id"] in animals],
        })
    counts = dict(session.execute(select(m.MatchReview.status, func.count()).group_by(m.MatchReview.status)).all())
    return {"counts": counts, "items": out, "can_resolve": "resolve_review" in ADMIN.get(user.role, set())}


class ReviewResolve(BaseModel):
    animal_id: int | None  # None — запись не относится ни к одному кандидату


@router.post("/reviews/{review_id}")
def resolve_review(review_id: int, body: ReviewResolve, user: m.User = Depends(current_user),
                   session: Session = Depends(get_session)):
    require_admin(user, "resolve_review")
    r = session.get(m.MatchReview, review_id)
    if r is None:
        raise HTTPException(404, "Запись не найдена")
    if body.animal_id is not None and body.animal_id not in {c["animal_id"] for c in r.candidates}:
        raise HTTPException(422, "Животное не входит в список кандидатов")
    t = session.get(m.Treatment, r.entity_id)
    t.animal_id = body.animal_id
    t.match_method = "manual"
    t.match_confidence = 1.0 if body.animal_id else 0.0
    r.status = "confirmed" if body.animal_id else "rejected"
    r.resolved_by_id, r.resolved_at = user.id, datetime.now()
    audit(session, user, "resolve", "treatment", t.id, body.animal_id,
          f"Сверка ветжурнала: «{r.raw_ref}» ({t.date:%d.%m.%Y}, {t.diagnosis}) → "
          + (f"животное id {body.animal_id}" if body.animal_id else "не относится к кандидатам"))
    session.commit()
    invalidate()
    return {"ok": True}


# ---------------------------------------------------------------- импорт


@router.post("/imports")
async def upload_import(file: UploadFile = File(...), user: m.User = Depends(current_user),
                        session: Session = Depends(get_session)):
    require_admin(user, "import")
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(422, "Нужен файл Excel (.xlsx)")
    content = await file.read()
    if len(content) > 50 * 1024 * 1024:
        raise HTTPException(413, "Файл больше 50 МБ")
    try:
        run = run_import(session, io.BytesIO(content), file.filename or "upload.xlsx", user.id)
    except Exception as e:  # повреждённый файл и т.п.
        raise HTTPException(422, f"Не удалось прочитать файл: {e}") from None
    invalidate()
    return {"id": run.id, "stats": run.stats}


class Feedback(BaseModel):
    useful: bool


@router.post("/usage/{event_id}/feedback")
def usage_feedback(event_id: int, body: Feedback, user: m.User = Depends(current_user),
                   session: Session = Depends(get_session)):
    if usage.set_feedback(session, user, event_id, body.useful) is None:
        raise HTTPException(404, "Сводка не найдена или открыта другим пользователем")
    return {"ok": True}


@router.get("/usage/ai")
def usage_ai(days: int = 30, user: m.User = Depends(current_user), session: Session = Depends(get_session)):
    if user.role == "operator":
        raise HTTPException(403, "Статистика доступна специалистам и руководителю")
    return usage.ai_stats(session, max(1, min(days, 365)))


@router.get("/audit")
def audit_log(limit: int = 100, user: m.User = Depends(current_user), session: Session = Depends(get_session)):
    if user.role == "operator":
        raise HTTPException(403, "Журнал изменений доступен специалистам и руководителю")
    rows = session.scalars(select(m.AuditLog).order_by(m.AuditLog.id.desc()).limit(min(limit, 500))).all()
    return [{"ts": r.ts.isoformat(timespec="minutes"), "user": r.user_name, "role": r.role, "action": r.action,
             "entity": r.entity, "animal_id": r.animal_id, "summary": r.summary} for r in rows]
