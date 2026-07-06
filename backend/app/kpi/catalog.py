"""Каталог 23 ключевых показателей эффективности (таблица 7 ВКР).

Каждый показатель описывается кодом, группой, направлением оптимизации
и границами допустимого диапазона для нормирования к шкале 0–100.
"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class KpiDef:
    code: str
    name: str
    group: str            # seo / tech / geo / aeo
    unit: str
    direction: str        # "up" — больше-лучше, "down" — меньше-лучше, "threshold" — порог
    lo: float             # нижняя граница диапазона нормирования
    hi: float             # верхняя граница диапазона нормирования
    target: float | None = None   # целевой ориентир / нормативный порог
    sources: tuple = field(default=())
    weight: float = 1.0   # вес показателя внутри группы


KPI_CATALOG: list[KpiDef] = [
    # Группа 1. Классическая поисковая оптимизация (SEO)
    KpiDef("avg_position", "Средняя позиция по ядру запросов", "seo", "поз.", "down", 1, 50, 10, ("gsc", "ya_wm", "serp")),
    KpiDef("top3_share", "Доля запросов в ТОП-3", "seo", "%", "up", 0, 100, None, ("gsc", "ya_wm")),
    KpiDef("top10_share", "Доля запросов в ТОП-10", "seo", "%", "up", 0, 100, None, ("gsc", "ya_wm")),
    KpiDef("visibility_index", "Индекс видимости в органической выдаче", "seo", "усл. ед.", "up", 0, 100, None, ("serp",)),
    KpiDef("organic_traffic", "Органический трафик (сессии)", "seo", "сессий", "up", 0, 100000, None, ("metrika",)),
    KpiDef("organic_ctr", "CTR из органической выдачи", "seo", "%", "up", 0, 30, None, ("gsc", "ya_wm")),
    KpiDef("brand_traffic_share", "Доля брендового трафика", "seo", "%", "up", 0, 100, 50, ("gsc", "metrika")),
    KpiDef("indexed_pages", "Число проиндексированных страниц", "seo", "стр.", "up", 0, 10000, None, ("gsc", "ya_wm")),
    KpiDef("ref_domains", "Ссылочная масса (реферирующие домены)", "seo", "дом.", "up", 0, 1000, None, ("external",)),
    # Группа 2. Техническое здоровье сайта
    KpiDef("lcp", "LCP — отрисовка основного контента", "tech", "с", "down", 0.5, 6.0, 2.5, ("crux",)),
    KpiDef("inp", "INP — отзывчивость интерфейса", "tech", "мс", "down", 50, 1000, 200, ("crux",)),
    KpiDef("cls", "CLS — визуальная стабильность", "tech", "усл. ед.", "down", 0, 0.5, 0.1, ("crux",)),
    KpiDef("cwv_good_share", "Доля URL с оценкой «Good» по CWV", "tech", "%", "threshold", 0, 100, 90, ("crux",)),
    KpiDef("crawl_error_share", "Доля страниц с ошибками сканирования", "tech", "%", "down", 0, 30, 0, ("gsc", "ya_wm")),
    # Группа 3. Локальное присутствие (GEO)
    KpiDef("local_pack_position", "Позиция в локальной выдаче (local pack)", "geo", "поз.", "down", 1, 20, 3, ("serp",)),
    KpiDef("maps_visibility", "Видимость в Яндекс.Картах / Google Maps", "geo", "%", "up", 0, 100, None, ("gbp", "ya_business")),
    KpiDef("nap_completeness", "Полнота карточки организации (NAP)", "geo", "%", "threshold", 0, 100, 100, ("gbp", "ya_business")),
    KpiDef("reviews_rating", "Средний рейтинг отзывов", "geo", "балл", "up", 1, 5, 4.5, ("gbp", "ya_business")),
    KpiDef("card_actions", "Целевые действия с карточки", "geo", "шт.", "up", 0, 5000, None, ("gbp", "ya_business")),
    # Группа 4. Присутствие в ответах поисковых систем (AEO)
    KpiDef("ai_block_share", "Доля запросов с AI-блоком (AIO / Нейро)", "aeo", "%", "up", 0, 100, None, ("serp",)),
    KpiDef("ai_citation_share", "Частота цитирования домена в AI-ответах", "aeo", "%", "up", 0, 100, None, ("serp",)),
    KpiDef("ai_cite_position", "Порядок цитирования домена в ответе", "aeo", "поз.", "down", 1, 10, 3, ("serp",)),
    KpiDef("schema_completeness", "Полнота микроразметки Schema.org", "aeo", "%", "threshold", 0, 100, 80, ("audit",)),
]

KPI_BY_CODE: dict[str, KpiDef] = {k.code: k for k in KPI_CATALOG}

GROUPS = ("seo", "tech", "geo", "aeo")

GROUP_NAMES = {
    "seo": "Классическая поисковая оптимизация",
    "tech": "Техническое здоровье сайта",
    "geo": "Локальное присутствие",
    "aeo": "Присутствие в ответах поисковых систем",
}
