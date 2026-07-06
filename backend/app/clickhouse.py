"""Колоночное хранилище временных рядов ClickHouse (раздел 3.3 ВКР).

Таблица партиционирована по месяцам и упорядочена по (project_id,
metric_code, ts) — типовые запросы дашбордов читают минимальный объём.
Движок ReplacingMergeTree делает повторную загрузку идемпотентной.

В пилотной конфигурации хранилище опционально (CLICKHOUSE_ENABLED);
чтение API выполняется из PostgreSQL, ClickHouse служит для тяжёлых
аналитических агрегаций по мере роста объёма данных.
"""
import logging

from app.config import settings
from app.connectors.base import FactRow

logger = logging.getLogger(__name__)

DDL = """
CREATE TABLE IF NOT EXISTS {db}.metrics (
    project_id  UInt32,
    source      LowCardinality(String),
    metric_code LowCardinality(String),
    keyword_id  UInt32 DEFAULT 0,
    url         String DEFAULT '',
    region_id   UInt16 DEFAULT 0,
    engine      LowCardinality(String) DEFAULT '',
    ts          DateTime64(0, 'UTC'),
    value       Float64,
    meta        String DEFAULT '{{}}'
)
ENGINE = ReplacingMergeTree
PARTITION BY toYYYYMM(ts)
ORDER BY (project_id, metric_code, ts, keyword_id, engine, source)
"""


def _client():
    import clickhouse_connect

    return clickhouse_connect.get_client(
        host=settings.clickhouse_host,
        port=settings.clickhouse_port,
        username=settings.clickhouse_user,
        password=settings.clickhouse_password,
    )


def init_schema() -> None:
    client = _client()
    client.command(f"CREATE DATABASE IF NOT EXISTS {settings.clickhouse_db}")
    client.command(DDL.format(db=settings.clickhouse_db))


def insert_facts(facts: list[FactRow]) -> None:
    import json

    client = _client()
    rows = [[f.project_id, f.source, f.metric_code, f.keyword_id or 0, f.url,
             f.region_id, f.engine, f.ts, f.value, json.dumps(f.meta, ensure_ascii=False)]
            for f in facts]
    client.insert(
        f"{settings.clickhouse_db}.metrics", rows,
        column_names=["project_id", "source", "metric_code", "keyword_id", "url",
                      "region_id", "engine", "ts", "value", "meta"],
    )
