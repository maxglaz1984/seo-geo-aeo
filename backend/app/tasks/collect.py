"""Задачи сбора данных: коннекторы официальных API и SERP-парсер.

Отказ одного коннектора не останавливает систему: сбой фиксируется
в журнале и в ленте уведомлений, остальные источники продолжают работу.
"""
import logging
from datetime import datetime, timezone

from sqlalchemy import select

from app.config import settings
from app.connectors.registry import CONNECTORS
from app.connectors.serp_parser import SerpParser
from app.database import SessionLocal
from app.etl.load import collection_window, load_facts
from app.models import (
    AIAnswer,
    AIEngine,
    CiteType,
    Engine,
    Keyword,
    Notification,
    Project,
    ProjectSource,
    Ranking,
)
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.tasks.collect.collect_project")
def collect_project(project_id: int) -> dict:
    """Сбор данных всех включённых API-коннекторов одного проекта."""
    db = SessionLocal()
    loaded, failed = 0, []
    try:
        sources = db.scalars(select(ProjectSource).where(
            ProjectSource.project_id == project_id, ProjectSource.enabled.is_(True))).all()
        date_from, date_to = collection_window()
        for source in sources:
            connector_cls = CONNECTORS.get(source.code)
            if connector_cls is None:  # serp обрабатывается отдельной задачей
                continue
            try:
                connector = connector_cls(project_id, source.credentials)
                facts = connector.run(date_from, date_to)
                loaded += load_facts(db, facts)
            except Exception as exc:
                failed.append(source.code)
                logger.exception("Сбой коннектора %s проекта %s", source.code, project_id)
                db.add(Notification(project_id=project_id, level="warning",
                                    message=f"Источник «{source.code}» недоступен: {exc}"))
                db.commit()
        return {"project_id": project_id, "loaded": loaded, "failed": failed}
    finally:
        db.close()


@celery_app.task(name="app.tasks.collect.collect_all_projects")
def collect_all_projects():
    db = SessionLocal()
    try:
        ids = db.scalars(select(Project.id).where(Project.is_active.is_(True))).all()
    finally:
        db.close()
    for pid in ids:
        collect_project.delay(pid)
    return {"scheduled": len(ids)}


@celery_app.task(name="app.tasks.collect.serp_crawl_project")
def serp_crawl_project(project_id: int) -> dict:
    """Обход выдачи: органические позиции и мониторинг ИИ-блоков (сценарий приложения 5, таблица П.5)."""
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        keywords = db.scalars(select(Keyword).where(Keyword.project_id == project_id)).all()
        proxies = [p for p in settings.serp_parser_proxies.split(",") if p]
        parser = SerpParser(proxies=proxies or None,
                            requests_per_hour=settings.serp_requests_per_hour,
                            region_id=project.region_id)
        now = datetime.now(timezone.utc)
        checked = 0

        for kw in keywords:
            for engine in project.engines:
                try:
                    result = (parser.parse_yandex(kw.phrase) if engine == "yandex"
                              else parser.parse_google(kw.phrase))
                except Exception:
                    logger.exception("Ошибка парсинга %s / %s", engine, kw.phrase)
                    continue

                position = result.domain_position(project.domain) or 101
                db.add(Ranking(keyword_id=kw.id, engine=Engine(engine),
                               position=position, checked_at=now,
                               url=next((u for u in result.organic
                                         if project.domain in u), "")))

                # Мониторинг ИИ-блоков — только для помеченных фраз
                if kw.ai_monitor and result.ai_engine:
                    cited, order, cite_type = result.citation(project.domain)
                    db.add(AIAnswer(
                        keyword_id=kw.id, ai_engine=AIEngine(result.ai_engine),
                        ai_present=result.ai_present, domain_cited=cited,
                        cite_position=order,
                        cite_type=CiteType(cite_type) if cite_type else None,
                        cited_urls=result.cited_urls,
                        snapshot_path=result.snapshot_path, checked_at=now,
                    ))
                elif kw.ai_monitor:
                    # состояние «no_AI_present» (альтернативный поток таблицы П.5)
                    db.add(AIAnswer(keyword_id=kw.id,
                                    ai_engine=(AIEngine.yandex_neuro if engine == "yandex"
                                               else AIEngine.google_aio),
                                    ai_present=False, checked_at=now))
                checked += 1
            db.commit()
        return {"project_id": project_id, "checked": checked}
    finally:
        db.close()


@celery_app.task(name="app.tasks.collect.serp_crawl_all_projects")
def serp_crawl_all_projects():
    db = SessionLocal()
    try:
        ids = db.scalars(select(Project.id).where(Project.is_active.is_(True))).all()
    finally:
        db.close()
    for pid in ids:
        serp_crawl_project.delay(pid)
    return {"scheduled": len(ids)}


@celery_app.task(name="app.tasks.collect.cwv_audit_all_projects")
def cwv_audit_all_projects():
    """Еженедельный аудит Core Web Vitals через коннектор CrUX/PSI."""
    db = SessionLocal()
    try:
        rows = db.execute(
            select(Project.id, Project.domain, ProjectSource.credentials)
            .join(ProjectSource, (ProjectSource.project_id == Project.id) & (ProjectSource.code == "crux"))
            .where(Project.is_active.is_(True), ProjectSource.enabled.is_(True))
        ).all()
        date_from, date_to = collection_window()
        for pid, domain, credentials in rows:
            creds = {"domain": domain, "api_key": settings.google_api_key, **(credentials or {})}
            try:
                connector = CONNECTORS["crux"](pid, creds)
                load_facts(db, connector.run(date_from, date_to))
            except Exception:
                logger.exception("Сбой аудита CWV проекта %s", pid)
        return {"audited": len(rows)}
    finally:
        db.close()
