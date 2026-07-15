"""Каталог 23 ключевых показателей эффективности (приложение 7, таблица П.7 ВКР).

Состав и нумерация показателей повторяют таблицу П.7: группа SEO — показатели
1–8, техническое здоровье — 9–13, GEO — 14–18, AEO — 19–23. Нумерация значима:
на неё ссылается текст работы (так, раздел 3.2 связывает экранную форму
мониторинга ИИ-ответов с показателями 19–21).

Каждый показатель описывается кодом, группой, направлением оптимизации
и границами допустимого диапазона для нормирования к шкале 0–100.

Две строки таблицы П.7 объединяют по два измерения («Доля запросов в ТОП-3 /
ТОП-10», «Количество и средний рейтинг отзывов»). В свёртку такая строка входит
одним нормированным значением по ведущему измерению, а второе собирается и
выводится в интерфейсе как сопутствующая метрика (COMPANION_METRICS).
"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class KpiDef:
    number: int           # номер показателя в таблице П.7
    code: str
    name: str
    group: str            # seo / tech / geo / aeo
    unit: str
    direction: str        # "up" — больше-лучше, "down" — меньше-лучше, "threshold" — порог
    lo: float             # нижняя граница диапазона нормирования kᵢ,min
    hi: float             # верхняя граница диапазона нормирования kᵢ,max
    target: float | None = None   # целевой ориентир / нормативный порог
    sources: tuple = field(default=())
    weight: float = 1.0   # вес показателя внутри группы (vg,i, по умолчанию равномерный)


KPI_CATALOG: list[KpiDef] = [
    # Группа 1. Классическая поисковая оптимизация (SEO) — показатели 1–8
    KpiDef(1, "avg_position", "Средняя позиция по ядру запросов", "seo", "поз.", "down", 1, 50, 10, ("gsc", "ya_wm", "serp")),
    KpiDef(2, "top10_share", "Доля запросов в ТОП-3 / ТОП-10", "seo", "%", "up", 0, 100, None, ("gsc", "ya_wm")),
    KpiDef(3, "visibility_index", "Индекс видимости в органической выдаче", "seo", "усл. ед.", "up", 0, 100, None, ("serp",)),
    KpiDef(4, "organic_traffic", "Органический трафик (сессии)", "seo", "сессий", "up", 0, 100000, None, ("metrika",)),
    KpiDef(5, "organic_ctr", "CTR из органической выдачи", "seo", "%", "up", 0, 30, None, ("gsc", "ya_wm")),
    KpiDef(6, "brand_traffic_share", "Доля брендового / небрендового трафика", "seo", "%", "up", 0, 100, 50, ("gsc", "metrika")),
    KpiDef(7, "indexed_pages", "Число проиндексированных страниц", "seo", "стр.", "up", 0, 10000, None, ("gsc", "ya_wm")),
    KpiDef(8, "ref_domains", "Ссылочная масса (реферирующие домены)", "seo", "дом.", "up", 0, 1000, None, ("external",)),
    # Группа 2. Техническое здоровье сайта — показатели 9–13
    KpiDef(9, "lcp", "LCP — отрисовка основного контента", "tech", "с", "down", 0.5, 6.0, 2.5, ("crux",)),
    KpiDef(10, "inp", "INP — отзывчивость интерфейса", "tech", "мс", "down", 50, 1000, 200, ("crux",)),
    KpiDef(11, "cls", "CLS — визуальная стабильность", "tech", "усл. ед.", "down", 0, 0.5, 0.1, ("crux",)),
    KpiDef(12, "cwv_good_share", "Доля URL с оценкой «Good» по CWV", "tech", "%", "threshold", 0, 100, 90, ("crux",)),
    KpiDef(13, "crawl_error_share", "Доля страниц с ошибками сканирования", "tech", "%", "down", 0, 30, 0, ("gsc", "ya_wm")),
    # Группа 3. Локальное присутствие (GEO) — показатели 14–18
    KpiDef(14, "local_pack_position", "Позиция в локальной выдаче (local pack)", "geo", "поз.", "down", 1, 20, 3, ("serp",)),
    KpiDef(15, "maps_visibility", "Видимость в Яндекс.Картах / Google Maps", "geo", "%", "up", 0, 100, None, ("gbp", "ya_business")),
    KpiDef(16, "nap_completeness", "Полнота карточки организации (NAP)", "geo", "%", "threshold", 0, 100, 100, ("gbp", "ya_business")),
    KpiDef(17, "reviews_rating", "Количество и средний рейтинг отзывов", "geo", "балл", "up", 1, 5, 4.5, ("gbp", "ya_business")),
    KpiDef(18, "card_actions", "Целевые действия с карточки (звонки, маршруты)", "geo", "шт.", "up", 0, 5000, None, ("gbp", "ya_business")),
    # Группа 4. Присутствие в ответах поисковых систем (AEO) — показатели 19–23
    KpiDef(19, "ai_block_share", "Доля запросов с AI-блоком (AIO / Нейро)", "aeo", "%", "up", 0, 100, None, ("serp",)),
    KpiDef(20, "ai_citation_share", "Частота цитирования домена в AI-ответах", "aeo", "%", "up", 0, 100, None, ("serp",)),
    KpiDef(21, "ai_cite_position", "Порядок цитирования домена в ответе", "aeo", "поз.", "down", 1, 10, 3, ("serp",)),
    KpiDef(22, "voice_answer_share", "Присутствие в голосовых / ответных выдачах", "aeo", "%", "up", 0, 100, None, ("serp",)),
    KpiDef(23, "schema_completeness", "Полнота микроразметки Schema.org (FAQ/HowTo)", "aeo", "%", "threshold", 0, 100, 80, ("audit",)),
]

KPI_BY_CODE: dict[str, KpiDef] = {k.code: k for k in KPI_CATALOG}

GROUPS = ("seo", "tech", "geo", "aeo")

GROUP_NAMES = {
    "seo": "Классическая поисковая оптимизация",
    "tech": "Техническое здоровье сайта",
    "geo": "Локальное присутствие",
    "aeo": "Присутствие в ответах поисковых систем",
}

# Метрики, которые собираются и выводятся в интерфейсе, но не входят в свёртку:
# либо второе измерение составной строки таблицы П.7, либо вспомогательные
# метрики экранных форм (FCP и TTFB дополняют карточки Core Web Vitals).
COMPANION_METRICS: dict[str, str] = {
    "top3_share": "Доля запросов в ТОП-3 (второе измерение показателя 2)",
    "reviews_count": "Количество отзывов (второе измерение показателя 17)",
    "fcp": "FCP — первая отрисовка контента",
    "ttfb": "TTFB — время до первого байта",
}

KPI_BY_GROUP: dict[str, tuple[KpiDef, ...]] = {
    g: tuple(k for k in KPI_CATALOG if k.group == g) for g in GROUPS
}


def inner_weights(group: str) -> dict[str, float]:
    """Нормированные внутригрупповые веса vg,i (Σ vg,i = 1 внутри группы)."""
    members = KPI_BY_GROUP[group]
    total = sum(k.weight for k in members)
    return {k.code: k.weight / total for k in members}
