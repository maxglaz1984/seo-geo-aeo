"""Демонстрационное наполнение БД (тестовый проект раздела 3.4 ВКР).

Создаёт администратора (admin / admin123), проект «Интернет-магазин кофемашин»
(shop-example.ru, регион Москва), 120 ключевых фраз и 16 недель истории:
замеры позиций в Яндексе и Google, метрики KPI всех четырёх групп,
фиксации ИИ-ответов, рекомендации и уведомления.

Данные воспроизводят числовые результаты работы, на которые ссылается текст:
* сводный дашборд (рисунок 8) — групповые агрегаты Ĝg последней недели
  80 / 66 / 72 / 59 при весах 0,40 / 0,20 / 0,20 / 0,20, то есть VVI = 71,4,
  и прирост индекса за месяц контрольного периода +12,3 балла (разделы 2.2, 3.4);
* мониторинг ИИ-ответов (рисунок 10) — 128 запросо-движковых комбинаций с
  ИИ-блоком, домен процитирован в 71 из них (55,5 %) (раздел 3.4).

Поэтому история строится «сверху вниз»: задаётся траектория групповых агрегатов,
затем каждому показателю назначается нормированная оценка (агрегат группы плюс
постоянное смещение показателя), и обратным преобразованием нормирования
восстанавливается сырое значение в единицах показателя. Смещения внутри группы
в сумме равны нулю, поэтому среднее нормированных оценок группы — при равномерных
внутригрупповых весах vg,i это и есть агрегат Ĝg — точно равно заданному.

Запуск: python -m scripts.seed_demo
"""
import math
import random
import zlib
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

# engine импортируется под псевдонимом, чтобы не конфликтовать с переменной
# цикла `for engine in (...)` внутри seed() (иначе Python сочтёт engine локальной)
from app.database import Base, SessionLocal, engine as db_engine
from app.connectors.registry import DEFAULT_ENABLED, SOURCE_META
from app.kpi.catalog import GROUPS, KPI_BY_CODE, KPI_BY_GROUP
from app.kpi.normalize import denormalize_value
from app.kpi.vvi import compute_vvi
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

# Границы нормирования по статистике тестового проекта (раздел 2.2): для
# масштабозависимых показателей нормативные умолчания каталога рассчитаны на
# крупные порталы и занижали бы оценку магазина среднего размера.
KPI_RANGES: dict[str, list[float]] = {
    "organic_traffic": [0, 12000],
    "organic_ctr": [0, 12],
    "brand_traffic_share": [0, 60],
    "indexed_pages": [0, 2500],
    "ref_domains": [0, 400],
    "inp": [50, 500],
    "crawl_error_share": [0, 10],
    "reviews_rating": [3.5, 5.0],
    "card_actions": [0, 600],
}

VVI_WEIGHTS = {"seo": 0.4, "tech": 0.2, "geo": 0.2, "aeo": 0.2}

# Траектория групповых агрегатов Ĝg по опорным неделям: старт наблюдения,
# конец периода накопления истории (неделя 11) и конец контрольного периода
# (неделя 15). Значения недели 11 дают VVI = 59,1, недели 15 — VVI = 71,4,
# то есть прирост за месяц контрольного периода ровно +12,3 балла.
GROUP_ANCHORS: dict[str, tuple[float, float, float]] = {
    "seo": (40.0, 68.0, 80.0),
    "tech": (30.0, 55.0, 66.0),
    "geo": (35.0, 60.0, 72.0),
    "aeo": (35.0, 44.5, 59.0),
}
ANCHOR_MID = 11  # неделя окончания периода накопления истории

# Постоянные смещения нормированных оценок показателей относительно агрегата
# своей группы. Внутри каждой группы сумма смещений равна нулю.
KPI_OFFSETS: dict[str, float] = {
    # SEO
    "avg_position": 0.0, "top10_share": -4.0, "visibility_index": 3.0,
    "organic_traffic": 5.0, "organic_ctr": -2.0, "brand_traffic_share": 0.0,
    "indexed_pages": 4.0, "ref_domains": -6.0,
    # Техническое здоровье
    "lcp": -6.0, "inp": -3.0, "cls": 6.0, "cwv_good_share": 0.0,
    "crawl_error_share": 3.0,
    # GEO
    "local_pack_position": 4.0, "maps_visibility": -4.0, "nap_completeness": 2.0,
    "reviews_rating": 8.0, "card_actions": -10.0,
    # AEO. Смещение ai_citation_share подобрано так, чтобы на последней неделе
    # частота цитирования составила 55,5 % — как на экранной форме рисунка 10.
    "ai_block_share": -32.3, "ai_citation_share": -3.5, "ai_cite_position": 12.0,
    "voice_answer_share": 11.8, "schema_completeness": 12.0,
}

# Показатели, снимаемые раздельно для мобильной и десктопной выдачи. Значения
# подбираются так, чтобы их среднее (именно оно попадает в свёртку) равнялось
# восстановленному из нормированной оценки значению.
MOBILE_PENALTY = 1.15

# Ровно эти числа приводит раздел 3.4 и показывает экранная форма рисунка 10
AI_COMBOS_WITH_BLOCK = 128
AI_COMBOS_CITED = 71

# Прогноз индекса на 4 недели вперёд: продолжение роста контрольного периода
# с затуханием (внедрённые рекомендации уже дали основной эффект)
VVI_FORECAST_4W = 74.6

TOP10_TARGET_SHARE = 0.76  # доля фраз, завершающих период в ТОП-10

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


def group_aggregate(group: str, week: int) -> float:
    """Заданный агрегат Ĝg группы на неделе: кусочно-линейно по опорным точкам."""
    start, mid, end = GROUP_ANCHORS[group]
    if week <= ANCHOR_MID:
        return start + (mid - start) * week / ANCHOR_MID
    return mid + (end - mid) * (week - ANCHOR_MID) / (WEEKS - 1 - ANCHOR_MID)


def _wiggle(code: str, week: int) -> float:
    """Недельные колебания показателя, обращающиеся в ноль на опорных неделях.

    Нужны, чтобы графики отдельных показателей не выглядели идеально линейными.
    На неделях 11 и 15 колебание равно нулю, поэтому агрегаты этих недель — а
    именно на них ссылается текст работы — воспроизводятся точно.
    """
    # амплитуда выводится из кода показателя устойчивым способом: встроенный
    # hash() для строк рандомизируется от запуска к запуску и сделал бы данные
    # невоспроизводимыми
    amplitude = 1.5 + (zlib.crc32(code.encode()) % 5) * 0.4
    return amplitude * math.sin(math.pi * (week - ANCHOR_MID) / 4.0)


def kpi_scores(week: int) -> dict[str, float]:
    """Нормированные оценки k̂ᵢ всех показателей на заданной неделе."""
    scores: dict[str, float] = {}
    for group in GROUPS:
        aggregate = group_aggregate(group, week)
        members = KPI_BY_GROUP[group]
        wiggles = {k.code: _wiggle(k.code, week) for k in members}
        # колебания центрируются, поэтому среднее оценок группы остаётся равным агрегату
        mean_wiggle = sum(wiggles.values()) / len(members)
        for kpi in members:
            score = aggregate + KPI_OFFSETS[kpi.code] + wiggles[kpi.code] - mean_wiggle
            scores[kpi.code] = max(0.0, min(100.0, score))
    return scores


def split_by_strategy(kpi_code: str, average: float) -> dict[str, float]:
    """Раскладывает среднее значение показателя на мобильную и десктопную выдачу."""
    direction = KPI_BY_CODE[kpi_code].direction
    if direction == "down":     # мобильная выдача хуже — значение больше
        desktop = 2.0 * average / (1.0 + MOBILE_PENALTY)
        return {"desktop": desktop, "mobile": desktop * MOBILE_PENALTY}
    desktop = 2.0 * average / (1.0 + 1.0 / MOBILE_PENALTY)   # хуже — значение меньше
    return {"desktop": desktop, "mobile": desktop / MOBILE_PENALTY}


def final_positions(count: int) -> list[float]:
    """Позиции фраз на конец периода: заданная доля в ТОП-10, остальные ниже.

    Согласованы с показателями SEO-группы: доля запросов в ТОП-10 и средняя
    позиция таблицы позиций не должны расходиться со значениями тех же
    показателей в свёртке индекса.
    """
    in_top10 = round(count * TOP10_TARGET_SHARE)
    positions = [random.uniform(1, 10) for _ in range(in_top10)]
    positions += [random.uniform(11, 40) for _ in range(count - in_top10)]
    random.shuffle(positions)
    return positions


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
                          region="Москва", region_id=213, owner_id=admin.id,
                          vvi_weights=dict(VVI_WEIGHTS), kpi_ranges=dict(KPI_RANGES))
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

        # --- история позиций: движение к целевому распределению последней недели
        start_positions = {kw.id: random.uniform(12, 48) for kw in keywords}
        end_positions = dict(zip((kw.id for kw in keywords), final_positions(len(keywords))))
        for week in range(WEEKS):
            ts = start + timedelta(weeks=week)
            progress = week / (WEEKS - 1)
            for kw in keywords:
                trend = (start_positions[kw.id] * (1 - progress)
                         + end_positions[kw.id] * progress)
                for engine in (Engine.yandex, Engine.google):
                    # в Google позиции проекта стабильно слабее, чем в Яндексе
                    drift = random.gauss(0, 1.6) + (1.5 if engine == Engine.google else 0)
                    # на последней неделе шум не добавляется: таблица позиций
                    # должна соответствовать целевой доле ТОП-10
                    if week == WEEKS - 1 and engine == Engine.yandex:
                        drift = 0.0
                    pos = max(1, min(101, round(trend + drift)))
                    db.add(Ranking(keyword_id=kw.id, engine=engine, position=pos,
                                   url=kw.target_url, checked_at=ts))

        # --- метрики KPI по неделям: обратное преобразование нормированных оценок
        def add_metric(code, value, week_ts, source="system", engine="", meta=None, url=""):
            db.add(Metric(project_id=project.id, source=source, metric_code=code,
                          engine=engine, ts=week_ts, value=value, meta=meta or {}, url=url))

        source_of = {"avg_position": "gsc", "top10_share": "ya_wm", "visibility_index": "serp",
                     "organic_traffic": "metrika", "organic_ctr": "gsc",
                     "brand_traffic_share": "metrika", "indexed_pages": "gsc",
                     "ref_domains": "external", "lcp": "crux", "inp": "crux", "cls": "crux",
                     "cwv_good_share": "crux", "crawl_error_share": "gsc",
                     "local_pack_position": "serp", "maps_visibility": "ya_business",
                     "nap_completeness": "ya_business", "reviews_rating": "ya_business",
                     "card_actions": "ya_business", "ai_block_share": "serp",
                     "ai_citation_share": "serp", "ai_cite_position": "serp",
                     "voice_answer_share": "serp", "schema_completeness": "audit"}
        split_codes = {"lcp", "inp", "cls", "cwv_good_share"}

        last_week_values: dict[str, float] = {}
        for week in range(WEEKS):
            ts = start + timedelta(weeks=week)
            scores = kpi_scores(week)
            for code, score in scores.items():
                kpi = KPI_BY_CODE[code]
                value = denormalize_value(kpi, score, KPI_RANGES)
                if week == WEEKS - 1:
                    last_week_values[code] = value
                if code in split_codes:
                    for strategy, strategy_value in split_by_strategy(code, value).items():
                        add_metric(code, strategy_value, ts, source_of[code],
                                   meta={"strategy": strategy})
                else:
                    engine = "yandex" if code == "organic_traffic" else ""
                    add_metric(code, value, ts, source_of[code], engine)

            # сопутствующие метрики: собираются и выводятся, но в свёртку не входят
            add_metric("top3_share", scores["top10_share"] * 0.42, ts, "ya_wm")
            add_metric("reviews_count", 84 + 6 * week, ts, "ya_business")
            progress = week / (WEEKS - 1)
            for strategy, factor in (("desktop", 1.0), ("mobile", MOBILE_PENALTY)):
                meta = {"strategy": strategy}
                add_metric("fcp", (1.9 - 0.4 * progress) * factor, ts, "crux", meta=meta)
                add_metric("ttfb", (820 - 180 * progress) * factor, ts, "crux", meta=meta)

        # Прогноз индекса на 4 недели: в работающей системе метрику пишет
        # еженедельный аналитический цикл (app/tasks/compute), который в свежей
        # установке ещё не отрабатывал. Без неё плитка прогноза на сводном
        # дашборде (рисунок 8) осталась бы пустой.
        add_metric("vvi_forecast_4w", VVI_FORECAST_4W, now, "system")

        # проблемные страницы для аудита CWV
        for url_slug, metric, value in [("catalog", "lcp", 3.4), ("delivery", "lcp", 2.9),
                                        ("cart", "inp", 320), ("compare", "cls", 0.21),
                                        ("brands", "inp", 260)]:
            db.add(Metric(project_id=project.id, source="crux", metric_code=metric,
                          url=f"https://{DOMAIN}/{url_slug}/", ts=now, value=value,
                          meta={"strategy": "mobile"}))

        # --- фиксации ИИ-ответов за контрольный период (последние 4 недели).
        # Состав фиксирован: 128 комбинаций с ИИ-блоком, домен процитирован в 71.
        ai_keywords = [kw for kw in keywords if kw.ai_monitor]
        slots = [(week, kw, ai_engine)
                 for week in range(WEEKS - 4, WEEKS)
                 for kw in ai_keywords
                 for ai_engine in (AIEngine.google_aio, AIEngine.yandex_neuro)]
        random.shuffle(slots)
        with_block = set(range(AI_COMBOS_WITH_BLOCK))
        cited_slots = set(range(AI_COMBOS_CITED))
        for idx, (week, kw, ai_engine) in enumerate(slots):
            # обход выдачи идёт в середине недели; смещение назад, а не вперёд —
            # иначе проверки последней недели получили бы дату в будущем
            ts = start + timedelta(weeks=week) - timedelta(days=2)
            ai_present = idx in with_block
            cited = idx in cited_slots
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

        # --- рекомендации и уведомления ---------------------------------------
        mobile_inp = split_by_strategy("inp", last_week_values["inp"])["mobile"]
        recs = [
            (KpiGroup.tech, "cwv_lcp", "Оптимизировать изображения и отложить загрузку скриптов (LCP)",
             "lcp", 3.1, 2.5, 8.4, 0.9, 6.0, RecStatus.done),
            (KpiGroup.seo, "content_rework", "Доработать страницы под просевшие запросы",
             "avg_position", 14.0, 10.0, 6.2, 0.75, 8.0, RecStatus.done),
            (KpiGroup.aeo, "schema_markup", "Дополнить микроразметку Schema.org (FAQPage, HowTo)",
             "schema_completeness", round(last_week_values["schema_completeness"], 1), 80.0,
             4.1, 0.75, 4.0, RecStatus.in_progress),
            (KpiGroup.aeo, "aeo_content", "Повысить структурированность контента под генеративные ответы",
             "ai_citation_share", round(last_week_values["ai_citation_share"], 1), 70.0,
             3.9, 0.5, 10.0, RecStatus.new),
            (KpiGroup.geo, "card_fill", "Заполнить недостающие атрибуты карточки организации",
             "nap_completeness", round(last_week_values["nap_completeness"], 1), 100.0,
             5.2, 0.5, 2.0, RecStatus.new),
            (KpiGroup.tech, "cwv_inp", "Сократить блокировки основного потока (INP)",
             "inp", round(mobile_inp), 200.0, 2.4, 0.75, 8.0, RecStatus.new),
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
                            message=f"INP на мобильных устройствах ({mobile_inp:.0f} мс) "
                                    f"превышает порог 200 мс."))
        db.add(Notification(project_id=project.id, level="info",
                            message="Домен процитирован в Яндекс Нейро по 12 новым запросам."))

        db.commit()

        # Контроль: агрегаты и индекс последней недели должны совпасть с работой
        result = compute_vvi(last_week_values, VVI_WEIGHTS, KPI_RANGES)
        print(f"Демо-данные загружены: проект «{project.name}», "
              f"{len(keywords)} фраз, {WEEKS} недель истории.")
        print(f"Группы последней недели: "
              + ", ".join(f"{g} {result.group_scores[g]}" for g in GROUPS))
        print(f"VVI = {result.vvi} (ожидается 71.4)")
        print(f"ИИ-ответы: {AI_COMBOS_WITH_BLOCK} комбинаций с ИИ-блоком, "
              f"{AI_COMBOS_CITED} цитирований "
              f"({100.0 * AI_COMBOS_CITED / AI_COMBOS_WITH_BLOCK:.1f} %)")
        print("Вход: admin / admin123")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
