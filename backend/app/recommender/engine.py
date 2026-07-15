"""Формирование приоритезированных рекомендаций (раздел 2.6 ВКР).

Приоритет = ожидаемый эффект × уверенность / трудоёмкость.
Ожидаемый эффект — вес показателя в VVI × величина отклонения от цели;
уверенность повышается, если отклонение подтверждено прогнозом и устойчиво
не менее двух периодов подряд; трудоёмкость — из справочника типовых работ.
Каждая рекомендация снабжается объяснением (показатель, факт, цель, вклад в VVI).
"""
from dataclasses import dataclass

from app.kpi.catalog import GROUP_NAMES, KPI_BY_CODE
from app.kpi.normalize import Ranges, normalize_value

# Справочник типовых работ: код KPI → (тип, заголовок, трудоёмкость в чел.-часах)
RULES: dict[str, tuple[str, str, float]] = {
    # SEO — семантика и контент
    "avg_position": ("content_rework", "Доработать страницы под просевшие запросы", 8.0),
    "top10_share": ("semantic_expand", "Расширить покрытие интентов семантического ядра", 12.0),
    "visibility_index": ("semantic_expand", "Проработать видимость по конкурентным кластерам", 12.0),
    "organic_ctr": ("snippet_rework", "Переработать заголовки и описания сниппетов", 4.0),
    "organic_traffic": ("content_rework", "Проработать контент страниц с падающим трафиком", 10.0),
    "brand_traffic_share": ("brand_work", "Развивать брендовые сигналы и узнаваемость", 12.0),
    "indexed_pages": ("index_fix", "Устранить причины выпадения страниц из индекса", 6.0),
    "ref_domains": ("link_building", "Нарастить качественную ссылочную массу", 16.0),
    # Техническое здоровье — задачи оптимизации по Core Web Vitals
    "lcp": ("cwv_lcp", "Оптимизировать изображения и отложить загрузку скриптов (LCP)", 6.0),
    "inp": ("cwv_inp", "Сократить блокировки основного потока (INP)", 8.0),
    "cls": ("cwv_cls", "Зафиксировать размеры медиа и рекламных блоков (CLS)", 4.0),
    "cwv_good_share": ("cwv_pages", "Оптимизировать страницы вне зоны «Good» по CWV", 10.0),
    "crawl_error_share": ("crawl_fix", "Устранить ошибки сканирования", 4.0),
    # GEO — действия с карточками организации
    "local_pack_position": ("local_boost", "Усилить локальные сигналы (категории, отзывы, ссылки)", 8.0),
    "maps_visibility": ("local_boost", "Расширить присутствие в каталогах и картах", 6.0),
    "nap_completeness": ("card_fill", "Заполнить недостающие атрибуты карточки организации", 2.0),
    "reviews_rating": ("reviews_work", "Организовать работу с отзывами (ответы, стимулирование)", 6.0),
    "card_actions": ("card_promo", "Актуализировать фото, акции и посты в карточке", 3.0),
    # AEO — структурированность контента и микроразметка
    "ai_block_share": ("aeo_monitor", "Расширить список фраз ИИ-мониторинга", 1.0),
    "ai_citation_share": ("aeo_content", "Повысить структурированность контента под генеративные ответы", 10.0),
    "ai_cite_position": ("aeo_content", "Усилить экспертность и цитируемость материалов (E-E-A-T)", 10.0),
    "voice_answer_share": ("aeo_answer", "Вынести прямой ответ в первые предложения страниц", 6.0),
    "schema_completeness": ("schema_markup", "Дополнить микроразметку Schema.org (FAQPage, HowTo)", 4.0),
}

SCORE_TRIGGER = 70.0  # нормированное значение, ниже которого показатель считается отклонившимся


@dataclass
class Draft:
    """Черновик рекомендации до сохранения в БД."""

    metric_code: str
    group: str
    rec_type: str
    title: str
    description: str
    fact_value: float
    target_value: float | None
    expected_effect: float
    confidence: float
    effort: float

    @property
    def priority(self) -> float:
        return round(self.expected_effect * self.confidence / max(self.effort, 0.1), 3)


def generate_recommendations(
    raw_values: dict[str, float],
    group_weights: dict[str, float],
    forecast_worsening: set[str] | None = None,
    persistent_codes: set[str] | None = None,
    ranges: Ranges = None,
) -> list[Draft]:
    """Формирует черновики рекомендаций по отклонившимся показателям.

    forecast_worsening — коды KPI, по которым прогноз предсказывает ухудшение;
    persistent_codes — коды, отклонение которых наблюдается ≥ 2 периодов подряд.
    Единичный выброс, не подтверждённый прогнозом, получает низкий приоритет.
    ranges — проектные границы нормирования (раздел 2.2).
    """
    forecast_worsening = forecast_worsening or set()
    persistent_codes = persistent_codes or set()
    drafts: list[Draft] = []

    for code, value in raw_values.items():
        kpi = KPI_BY_CODE.get(code)
        rule = RULES.get(code)
        if kpi is None or rule is None:
            continue
        score = normalize_value(kpi, value, ranges)
        if score >= SCORE_TRIGGER:
            continue

        rec_type, title, effort = rule
        deviation = (SCORE_TRIGGER - score) / 100.0                    # величина отклонения 0…0.7
        group_w = group_weights.get(kpi.group, 0.25)
        expected_effect = round(group_w * deviation * 100.0, 2)       # потенциальный вклад в VVI

        confidence = 0.5
        if code in forecast_worsening:
            confidence += 0.25   # подтверждено прогнозом
        if code in persistent_codes:
            confidence += 0.25   # устойчиво ≥ 2 периодов

        target = kpi.target if kpi.target is not None else kpi.hi
        description = (
            f"Показатель «{kpi.name}» ({GROUP_NAMES[kpi.group]}): "
            f"фактическое значение {value:g} {kpi.unit} при целевом ориентире {target:g} {kpi.unit}. "
            f"Нормированная оценка {score:.0f}/100; потенциальный вклад в индекс VVI — "
            f"до {expected_effect:.1f} балла."
        )
        drafts.append(Draft(
            metric_code=code, group=kpi.group, rec_type=rec_type, title=title,
            description=description, fact_value=value, target_value=target,
            expected_effect=expected_effect, confidence=round(min(confidence, 1.0), 2),
            effort=effort,
        ))

    drafts.sort(key=lambda d: d.priority, reverse=True)
    return drafts
