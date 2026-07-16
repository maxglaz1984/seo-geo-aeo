"""Аналитические ресурсы: позиции, VVI, ИИ-ответы, Core Web Vitals, дашборд, прогноз."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_project
from app.database import get_db
from app.models import Keyword, Notification, Project, RecStatus, Recommendation
from app.services import analytics

router = APIRouter(prefix="/projects", tags=["analytics"])


@router.get("/{project_id}/rankings/summary")
def rankings_summary(project: Project = Depends(get_project), db: Session = Depends(get_db),
                     period_days: int = Query(default=30, le=365)):
    return {"items": analytics.rankings_summary(db, project.id, period_days)}


@router.get("/{project_id}/rankings/series")
def rankings_series(keyword_id: int, project: Project = Depends(get_project),
                    db: Session = Depends(get_db),
                    date_from: datetime | None = None, date_to: datetime | None = None):
    kw = db.get(Keyword, keyword_id)
    if kw is None or kw.project_id != project.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Фраза не найдена")
    date_to = date_to or datetime.now(timezone.utc)
    date_from = date_from or date_to - timedelta(days=180)
    return {"points": analytics.ranking_series(db, keyword_id, date_from, date_to)}


@router.get("/{project_id}/vvi")
def vvi(project: Project = Depends(get_project), db: Session = Depends(get_db),
        weeks: int = Query(default=26, le=104)):
    current = analytics.vvi_current(db, project, weeks)
    forecast = None
    if current["series"]:
        # Опережающий сигнал: прогноз VVI из сохранённой метрики (задача compute)
        from app.models import Metric

        row = db.scalar(select(Metric).where(
            Metric.project_id == project.id, Metric.metric_code == "vvi_forecast_4w",
        ).order_by(Metric.ts.desc()))
        forecast = round(row.value, 1) if row else None
    return {"current": {k: v for k, v in current.items() if k != "series"},
            "forecast_4w": forecast, "series": current["series"]}


@router.get("/{project_id}/dashboard")
def dashboard(project: Project = Depends(get_project), db: Session = Depends(get_db)):
    payload = analytics.dashboard_payload(db, project)
    payload["notifications"] = [
        {"id": n.id, "level": n.level, "message": n.message,
         "created_at": n.created_at.isoformat()}
        for n in db.scalars(select(Notification).where(Notification.project_id == project.id)
                            .order_by(Notification.created_at.desc()).limit(10))
    ]
    payload["top_recommendations"] = [
        {"id": r.id, "title": r.title, "group": r.group.value, "priority": r.priority}
        for r in db.scalars(select(Recommendation)
                            .where(Recommendation.project_id == project.id,
                                   Recommendation.status == RecStatus.new)
                            .order_by(Recommendation.priority.desc()).limit(5))
    ]
    return payload


@router.get("/{project_id}/ai-answers/summary")
def ai_answers(project: Project = Depends(get_project), db: Session = Depends(get_db),
               period_days: int = Query(default=30, le=365)):
    return analytics.ai_answers_summary(db, project.id, period_days)


@router.get("/{project_id}/webvitals")
def webvitals(project: Project = Depends(get_project), db: Session = Depends(get_db),
              strategy: str = Query(default="mobile", pattern="^(mobile|desktop)$")):
    return analytics.webvitals_summary(db, project.id, strategy)


@router.get("/{project_id}/metrics")
def metrics(project: Project = Depends(get_project), db: Session = Depends(get_db),
            codes: str = "", date_from: datetime | None = None,
            date_to: datetime | None = None, limit: int = Query(default=1000, le=10000),
            offset: int = 0):
    """Чтение временных рядов показателей (интеграции CRM/BI через REST API)."""
    from app.models import Metric

    q = select(Metric).where(Metric.project_id == project.id)
    if codes:
        q = q.where(Metric.metric_code.in_(codes.split(",")))
    if date_from:
        q = q.where(Metric.ts >= date_from)
    if date_to:
        q = q.where(Metric.ts <= date_to)
    rows = db.scalars(q.order_by(Metric.ts).limit(limit).offset(offset)).all()
    return {"items": [{"metric_code": m.metric_code, "source": m.source, "engine": m.engine,
                       "ts": m.ts.isoformat(), "value": m.value} for m in rows]}


@router.get("/{project_id}/reports")
def report(fmt: str = Query(default="pdf", pattern="^(pdf|xlsx)$"),
           project: Project = Depends(get_project), db: Session = Depends(get_db)):
    """Экспорт отчёта о видимости в PDF или XLSX (ФТ-12, ресурс /reports).

    Отчёт формируется по текущему состоянию проекта и отдаётся как вложение.
    """
    from fastapi.responses import Response

    from app.services.reports import build_report

    content, filename, media = build_report(db, project, fmt)
    return Response(
        content=content, media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
