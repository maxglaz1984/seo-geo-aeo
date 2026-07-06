"""Демонстрационное наполнение БД (тестовый проект раздела 3.4 ВКР).

Создаёт администратора (admin / admin123), проект «Интернет-магазин кофемашин»
(shop-example.ru, регион Москва), 120 ключевых фраз и 16 недель истории:
замеры позиций в Яндексе и Google, метрики KPI всех четырёх групп,
фиксации ИИ-ответов, рекомендации и уведомления.

Запуск: python -m scripts.seed_demo
"""
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

# engine импортируется под псевдонимом, чтобы не конфликтовать с переменной
# цикла `for engine in (...)` внутри seed() (иначе Python сочтёт engine локальной)
from app.database import Base, SessionLocal, engine as db_engine
from app.connectors.registry import DEFAULT_ENABLED, SOURCE_META
from app.models import (
    AIAnswer,
    AIEngine,
    CiteType,
    Engine,
    Keyword,
    KpiGroup,
    Metric,
    Notification,
    Project,
    ProjectSource,
    Ranking,
    RecStatus,
    Recommendation,
    Role,
    User,
)
from app.security import hash_password

random.seed(42)

WEEKS = 16
DOMAIN = "shop-example.ru"

PHRASE_TEMPLATES = [
    "купить кофемашину {}", "кофемашина {} цена", "кофемашина {} отзывы",
    "{} кофемашина для дома", "ремонт кофемашин {}", "кофемашина {} москва",
    "лучшая кофемашина {}", "кофемашина {} рассрочка",
]
BRANDS = ["delonghi", "philips", "jura", "saeco", "krups", "melitta", "nivona",
          "siemens", "bosch", "gaggia", "smeg", "polaris", "redmond", "vitek", "kitfort"]


def build_phrases() -> list[str]:
    phrases = []
    for brand in BRANDS:
        for tpl in PHRASE_TEMPLATES:
            phrases.append(tpl.format(brand))
    return phrases[:120]


def seed():
    Base.metadata.create_all(bind=db_engine)
    db = SessionLocal()
    try:
        if db.scalar(select(User).where(User.username == "admin")):
            print("Демо-данные уже загружены — пропуск.")
            return

        admin = User(username="admin", email="admin@example.com", full_name="Администратор",
                     hashed_password=hash_password("admin123"), role=Role.admin)
        db.add(admin)
        db.flush()

        project = Project(name="Интернет-магазин кофемашин", domain=DOMAIN,
                          region="Москва", region_id=213, owner_id=admin.id)
        db.add(project)
        db.flush()
        for meta in SOURCE_META:
            db.add(ProjectSource(project_id=project.id, code=meta["code"],
                                 enabled=meta["code"] in DEFAULT_ENABLED))

        keywords = []
        for i, phrase in enumerate(build_phrases()):
            kw = Keyword(project_id=project.id, phrase=phrase,
                         intent="transactional" if "купить" in phrase or "цена" in phrase
                         else "informational",
                         priority=random.randint(1, 5),
                         frequency=random.choice([50, 120, 300, 700, 1500, 3200, 5400]),
                         target_url=f"https://{DOMAIN}/catalog/{phrase.split()[-1]}/",
                         ai_monitor=i % 2 == 0)
            db.add(kw)
            keywords.append(kw)
        db.flush()

        now = datetime.now(timezone.utc).replace(hour=6, minute=0, second=0, microsecond=0)
        start = now - timedelta(weeks=WEEKS - 1)

        # --- история позиций: постепенное улучшение с шумом -----------------
        base_positions = {kw.id: random.uniform(5, 45) for kw in keywords}
        for week in range(WEEKS):
            ts = start + timedelta(weeks=week)
            improvement = week * 0.35  # тренд улучшения за период наблюдения
            for kw in keywords:
                for engine in (Engine.yandex, Engine.google):
                    drift = random.gauss(0, 2.5) + (1.5 if engine == Engine.google else 0)
                    pos = max(1, min(101, round(base_positions[kw.id] - improvement + drift)))
                    db.add(Ranking(keyword_id=kw.id, engine=engine, position=pos,
                                   url=kw.target_url, checked_at=ts))

        # --- метрики KPI по неделям ------------------------------------------
        def add_metric(code, value, week_ts, source="system", engine="", meta=None, url=""):
            db.add(Metric(project_id=project.id, source=source, metric_code=code,
                          engine=engine, ts=week_ts, value=value, meta=meta or {}, url=url))

        for week in range(WEEKS):
            ts = start + timedelta(weeks=week)
            p = week / (WEEKS - 1)  # прогресс 0…1
            add_metric("avg_position", 24 - 10 * p + random.gauss(0, 1), ts, "gsc")
            add_metric("top3_share", 8 + 10 * p + random.gauss(0, 1), ts, "ya_wm")
            add_metric("top10_share", 28 + 22 * p + random.gauss(0, 2), ts, "ya_wm")
            add_metric("visibility_index", 30 + 25 * p + random.gauss(0, 2), ts, "serp")
            add_metric("organic_traffic", 5200 + 3800 * p + random.gauss(0, 300), ts, "metrika", "yandex")
            add_metric("organic_ctr", 3.1 + 1.9 * p + random.gauss(0, 0.2), ts, "gsc")
            add_metric("brand_traffic_share", 38 + 6 * p, ts, "metrika")
            add_metric("indexed_pages", 1450 + 40 * week, ts, "gsc")
            add_metric("ref_domains", 210 + 6 * week, ts, "external")

            strategy_values = {"mobile": 1.15, "desktop": 1.0}
            for strategy, factor in strategy_values.items():
                meta = {"strategy": strategy}
                add_metric("lcp", (3.1 - 0.7 * p) * factor, ts, "crux", meta=meta)
                add_metric("inp", (240 - 55 * p) * factor, ts, "crux", meta=meta)
                add_metric("cls", 0.14 - 0.05 * p, ts, "crux", meta=meta)
                add_metric("fcp", (1.9 - 0.4 * p) * factor, ts, "crux", meta=meta)
                add_metric("ttfb", (820 - 180 * p) * factor, ts, "crux", meta=meta)
                add_metric("cwv_good_share", 62 + 27 * p, ts, "crux", meta=meta)
            add_metric("crawl_error_share", 4.5 - 3.0 * p, ts, "gsc")

            add_metric("local_pack_position", max(1, round(6 - 3 * p)), ts, "serp")
            add_metric("maps_visibility", 41 + 21 * p, ts, "ya_business")
            add_metric("nap_completeness", 78 + 22 * p, ts, "ya_business")
            add_metric("reviews_rating", 4.2 + 0.35 * p, ts, "ya_business")
            add_metric("card_actions", 310 + 160 * p + random.gauss(0, 20), ts, "ya_business")

            add_metric("ai_block_share", 12 + 14 * p, ts, "serp")
            add_metric("ai_citation_share", 30 + 25 * p, ts, "serp")
            add_metric("ai_cite_position", 4.5 - 1.8 * p, ts, "serp")
            add_metric("schema_completeness", 55 + 30 * p, ts, "audit")

        # проблемные страницы для аудита CWV
        for url_slug, metric, value in [("catalog", "lcp", 3.4), ("delivery", "lcp", 2.9),
                                        ("cart", "inp", 320), ("compare", "cls", 0.21),
                                        ("brands", "inp", 260)]:
            db.add(Metric(project_id=project.id, source="crux", metric_code=metric,
                          url=f"https://{DOMAIN}/{url_slug}/", ts=now, value=value,
                          meta={"strategy": "mobile"}))

        # --- фиксации ИИ-ответов (последние 4 недели, 128 комбинаций с ИИ-блоком)
        ai_keywords = [kw for kw in keywords if kw.ai_monitor]
        combos = 0
        for week in range(WEEKS - 4, WEEKS):
            ts = start + timedelta(weeks=week, days=2)
            for kw in ai_keywords:
                for ai_engine in (AIEngine.google_aio, AIEngine.yandex_neuro):
                    ai_present = random.random() < 0.27
                    if ai_present:
                        combos += 1
                    cited = ai_present and random.random() < 0.555
                    db.add(AIAnswer(
                        keyword_id=kw.id, ai_engine=ai_engine, ai_present=ai_present,
                        domain_cited=cited,
                        cite_position=random.randint(1, 6) if cited else None,
                        cite_type=random.choice([CiteType.direct_link, CiteType.direct_link,
                                                 CiteType.brand_mention, CiteType.text_quote])
                        if cited else None,
                        cited_urls=[f"https://{DOMAIN}/blog/guide/"] if cited else [],
                        checked_at=ts,
                    ))
        print(f"Комбинаций с ИИ-блоком: {combos}")

        # --- рекомендации и уведомления ---------------------------------------
        recs = [
            (KpiGroup.tech, "cwv_lcp", "Оптимизировать изображения и отложить загрузку скриптов (LCP)",
             "lcp", 3.1, 2.5, 8.4, 0.9, 6.0, RecStatus.done),
            (KpiGroup.seo, "content_rework", "Доработать страницы под просевшие запросы",
             "avg_position", 14.0, 10.0, 6.2, 0.75, 8.0, RecStatus.done),
            (KpiGroup.aeo, "schema_markup", "Дополнить микроразметку Schema.org (FAQPage, HowTo)",
             "schema_completeness", 68.0, 80.0, 4.1, 0.75, 4.0, RecStatus.in_progress),
            (KpiGroup.aeo, "aeo_content", "Повысить структурированность контента под генеративные ответы",
             "ai_citation_share", 48.0, 60.0, 3.9, 0.5, 10.0, RecStatus.new),
            (KpiGroup.geo, "reviews_work", "Организовать работу с отзывами (ответы, стимулирование)",
             "reviews_rating", 4.4, 4.5, 1.8, 0.5, 6.0, RecStatus.new),
            (KpiGroup.tech, "cwv_inp", "Сократить блокировки основного потока (INP)",
             "inp", 214.0, 200.0, 2.4, 0.75, 8.0, RecStatus.new),
        ]
        for group, rec_type, title, code, fact, target, effect, conf, effort, rec_status in recs:
            db.add(Recommendation(
                project_id=project.id, group=group, rec_type=rec_type, title=title,
                description=(f"Показатель «{code}»: фактическое значение {fact:g} при цели {target:g}. "
                             f"Потенциальный вклад в индекс VVI — до {effect:g} балла."),
                metric_code=code, fact_value=fact, target_value=target,
                expected_effect=effect, confidence=conf, effort=effort,
                priority=round(effect * conf / effort, 3), status=rec_status,
                created_at=now - timedelta(weeks=3),
            ))

        db.add(Notification(project_id=project.id, level="info",
                            message="Еженедельный сбор данных завершён: 6 источников, пропусков нет."))
        db.add(Notification(project_id=project.id, level="warning",
                            message="INP на мобильных устройствах (214 мс) превышает порог 200 мс."))
        db.add(Notification(project_id=project.id, level="info",
                            message="Домен процитирован в Яндекс Нейро по 12 новым запросам."))

        db.commit()
        print(f"Демо-данные загружены: проект «{project.name}», "
              f"{len(keywords)} фраз, {WEEKS} недель истории.")
        print("Вход: admin / admin123")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
