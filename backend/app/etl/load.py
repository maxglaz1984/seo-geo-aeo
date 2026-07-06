"""Загрузка канонических фактов в хранилище.

Идемпотентность: перед вставкой удаляются строки с тем же логическим
ключом (project_id, source, metric_code, keyword_id, engine, ts) —
повторный запуск задачи сбора не порождает двойных значений
(в ClickHouse ту же роль играет движок ReplacingMergeTree).

Инкрементальность: коннекторы запрашивают скользящее окно предыдущих
трёх суток, т.к. источники (в частности GSC) уточняют данные задним числом.
"""
import logging
from datetime import date, timedelta

from sqlalchemy import and_, delete
from sqlalchemy.orm import Session

from app.clickhouse import insert_facts as ch_insert
from app.config import settings
from app.connectors.base import FactRow
from app.models import Metric

logger = logging.getLogger(__name__)

RELOAD_WINDOW_DAYS = 3  # скользящее окно перезагрузки


def collection_window(today: date | None = None) -> tuple[date, date]:
    """Окно сбора: «вчера» плюс три предыдущих дня."""
    today = today or date.today()
    return today - timedelta(days=RELOAD_WINDOW_DAYS + 1), today - timedelta(days=1)


def load_facts(db: Session, facts: list[FactRow]) -> int:
    """Идемпотентная загрузка фактов в PostgreSQL (+ зеркало в ClickHouse)."""
    if not facts:
        return 0

    for row in facts:
        db.execute(delete(Metric).where(and_(
            Metric.project_id == row.project_id,
            Metric.source == row.source,
            Metric.metric_code == row.metric_code,
            Metric.keyword_id.is_(None) if row.keyword_id is None else Metric.keyword_id == row.keyword_id,
            Metric.engine == row.engine,
            Metric.ts == row.ts,
        )))
        db.add(Metric(
            project_id=row.project_id, source=row.source, metric_code=row.metric_code,
            keyword_id=row.keyword_id, url=row.url, region_id=row.region_id,
            engine=row.engine, ts=row.ts, value=row.value, meta=row.meta,
        ))
    db.commit()

    if settings.clickhouse_enabled:
        try:
            ch_insert(facts)
        except Exception:  # сбой зеркала не останавливает конвейер
            logger.exception("Ошибка записи в ClickHouse; данные сохранены в PostgreSQL")

    return len(facts)
