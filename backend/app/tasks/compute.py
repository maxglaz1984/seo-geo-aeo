"""Аналитический цикл (блок-схема рисунка 7 ВКР):

загрузка метрик → расчёт KPI по группам → нормирование → свёртка VVI →
пороговое правило → [прогноз → формирование рекомендаций] | фиксация снимка.
"""
import logging
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy import select

from app.database import SessionLocal
from app.etl.load import load_facts
from app.connectors.base import FactRow
from app.kpi.catalog import GROUP_NAMES
from app.kpi.quality import InvariantViolation, cross_check_business_metric
from app.kpi.vvi import compute_vvi, deviation_signal
from app.models import (
    Keyword,
    KpiGroup,
    Notification,
    Project,
    Ranking,
    RecStatus,
    Recommendation,
)
from app.recommender.engine import generate_recommendations
from app.services.analytics import latest_raw_values, vvi_series
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


def _rankings_frame(db, project_id: int) -> pd.DataFrame:
    rows = db.execute(
        select(Ranking.keyword_id, Ranking.checked_at, Ranking.position)
        .join(Keyword, Ranking.keyword_id == Keyword.id)
        .where(Keyword.project_id == project_id)
    ).all()
    return pd.DataFrame(rows, columns=["keyword_id", "week", "position"])


@celery_app.task(name="app.tasks.compute.analytics_cycle")
def analytics_cycle(project_id: int) -> dict:
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        raw = latest_raw_values(db, project_id)
        if not raw:
            return {"project_id": project_id, "status": "no_data"}

        # Свёртка VVI и пороговое правило управления по отклонению.
        # Нарушение инварианта расчётного ядра останавливает расчёт по проекту:
        # инцидент фиксируется в журнале и ленте уведомлений, а не даёт
        # молчаливо искажённое число (раздел 2.2.1).
        try:
            result = compute_vvi(raw, project.vvi_weights, project.kpi_ranges)
            series = vvi_series(db, project)
        except InvariantViolation as exc:
            logger.error("Расчёт индекса по проекту %s остановлен: %s", project_id, exc)
            db.add(Notification(project_id=project_id, level="error",
                                message=f"Расчёт индекса остановлен. {exc}"))
            db.commit()
            return {"project_id": project_id, "status": "invariant_violation",
                    "reason": str(exc)}

        # Кросс-проверка индекса с независимой бизнес-метрикой
        divergence = cross_check_business_metric(series)
        if divergence:
            logger.warning("Проект %s: %s", project_id, divergence)
            db.add(Notification(project_id=project_id, level="warning", message=divergence))

        previous = series[-2]["vvi"] if len(series) >= 2 else None
        need_recs, reason = deviation_signal(result.vvi, previous,
                                             project.vvi_threshold, project.vvi_max_drop,
                                             reliable=result.reliable)

        # Индекс, рассчитанный по неполному составу показателей, исключается
        # из формирования сигналов до устранения причины (раздел 2.2.1)
        if not result.reliable:
            groups = ", ".join(GROUP_NAMES[g] for g in result.incomplete_groups)
            logger.warning("Проект %s: неполные данные по группам %s", project_id, groups)
            db.add(Notification(
                project_id=project_id, level="warning",
                message=(f"Индекс помечен признаком «неполные данные»: недостаточно "
                         f"показателей по группам — {groups}. Сигналы и рекомендации "
                         f"не формируются до восполнения данных."),
            ))

        now = datetime.now(timezone.utc)
        if not need_recs:
            # Ветвь «сохранить отчёт без изменений»: фиксация снимка состояния
            load_facts(db, [FactRow(project_id=project_id, source="system",
                                    metric_code="vvi_snapshot", ts=now, value=result.vvi)])
            return {"project_id": project_id, "vvi": result.vvi, "recommendations": 0}

        db.add(Notification(project_id=project_id, level="warning", message=reason))

        # Прогнозный контур: опережающий сигнал для приоритизации
        forecast_worsening: set[str] = set()
        frame = _rankings_frame(db, project_id)
        if len(frame) >= 100:
            try:
                from app.forecast.model import PositionForecaster

                forecaster = PositionForecaster(horizon_weeks=4)
                forecaster.fit(frame)
                pred = forecaster.predict(frame)
                worsening_share = (pred["predicted_position"] > pred["current_position"] + 1).mean()
                if worsening_share > 0.3:
                    forecast_worsening.add("avg_position")
                # Прогноз VVI (аппроксимация по доле ухудшающихся фраз)
                vvi_forecast = max(0.0, result.vvi - 10.0 * worsening_share)
                load_facts(db, [FactRow(project_id=project_id, source="system",
                                        metric_code="vvi_forecast_4w", ts=now, value=vvi_forecast)])
            except Exception:
                logger.exception("Прогноз недоступен для проекта %s", project_id)

        # Устойчивость отклонения: показатель просел ≥ 2 периодов подряд
        persistent: set[str] = set()
        if len(series) >= 3:
            for group, score in result.group_scores.items():
                if (series[-2]["groups"].get(group, 100) > score
                        and series[-3]["groups"].get(group, 100) > series[-2]["groups"].get(group, 100)):
                    persistent.update(k for k, v in raw.items()
                                      if k in result.normalized and result.normalized[k] < 70)

        drafts = generate_recommendations(raw, project.vvi_weights,
                                          forecast_worsening, persistent,
                                          ranges=project.kpi_ranges)
        # Не дублируем уже открытые рекомендации по тому же показателю
        open_codes = set(db.scalars(select(Recommendation.metric_code).where(
            Recommendation.project_id == project_id,
            Recommendation.status.in_([RecStatus.new, RecStatus.in_progress]))))
        created = 0
        for d in drafts:
            if d.metric_code in open_codes:
                continue
            db.add(Recommendation(
                project_id=project_id, group=KpiGroup(d.group), rec_type=d.rec_type,
                title=d.title, description=d.description, metric_code=d.metric_code,
                fact_value=d.fact_value, target_value=d.target_value,
                expected_effect=d.expected_effect, confidence=d.confidence,
                effort=d.effort, priority=d.priority,
            ))
            created += 1
        db.commit()

        load_facts(db, [FactRow(project_id=project_id, source="system",
                                metric_code="vvi_snapshot", ts=now, value=result.vvi)])
        return {"project_id": project_id, "vvi": result.vvi, "recommendations": created}
    finally:
        db.close()


@celery_app.task(name="app.tasks.compute.analytics_cycle_all_projects")
def analytics_cycle_all_projects():
    db = SessionLocal()
    try:
        ids = db.scalars(select(Project.id).where(Project.is_active.is_(True))).all()
    finally:
        db.close()
    for pid in ids:
        analytics_cycle.delay(pid)
    return {"scheduled": len(ids)}
