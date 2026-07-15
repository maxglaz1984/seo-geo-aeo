"""Планировщик Celery: распределённый запуск ETL-задач по расписанию.

Суточные квоты источников учитываются распределением задач во времени.
"""
from celery import Celery
from celery.schedules import crontab

from app.config import settings

celery_app = Celery(
    "vvi",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.tasks.collect", "app.tasks.compute"],
)

celery_app.conf.update(
    timezone="UTC",
    task_acks_late=True,           # задача подтверждается после выполнения (устойчивость к сбоям воркера)
    worker_prefetch_multiplier=1,  # честное распределение длинных ETL-задач
    task_soft_time_limit=3300,
    task_time_limit=3600,
)

celery_app.conf.beat_schedule = {
    # Ежесуточный сбор из официальных API (ночью, до начала рабочего дня)
    "collect-all-daily": {
        "task": "app.tasks.collect.collect_all_projects",
        "schedule": crontab(hour=3, minute=0),
    },
    # Ежесуточный обход SERP-парсером (позиции + ИИ-блоки), сценарий приложения 5 (таблица П.5)
    "serp-crawl-daily": {
        "task": "app.tasks.collect.serp_crawl_all_projects",
        "schedule": crontab(hour=4, minute=30),
    },
    # Еженедельный аудит Core Web Vitals (свежесть CrUX ≤ 28 дней), сценарий приложения 6 (таблица П.6)
    "cwv-audit-weekly": {
        "task": "app.tasks.collect.cwv_audit_all_projects",
        "schedule": crontab(hour=6, minute=0, day_of_week=1),
    },
    # Еженедельный аналитический цикл: KPI → VVI → отклонение → прогноз → рекомендации
    "analytics-cycle-weekly": {
        "task": "app.tasks.compute.analytics_cycle_all_projects",
        "schedule": crontab(hour=7, minute=0, day_of_week=1),
    },
}
