"""Каталог коннекторов. Добавление нового источника — один класс-коннектор
и запись здесь, без изменений в аналитическом и презентационном коде.
"""
from app.connectors.base import BaseConnector
from app.connectors.business import GoogleBusinessConnector, YandexBusinessConnector
from app.connectors.ga4 import LEGAL_WARNING as GA4_WARNING
from app.connectors.ga4 import Ga4Connector
from app.connectors.gsc import GscConnector
from app.connectors.pagespeed import PageSpeedConnector
from app.connectors.yandex_metrika import YandexMetrikaConnector
from app.connectors.yandex_webmaster import YandexWebmasterConnector

CONNECTORS: dict[str, type[BaseConnector]] = {
    GscConnector.code: GscConnector,
    YandexWebmasterConnector.code: YandexWebmasterConnector,
    YandexMetrikaConnector.code: YandexMetrikaConnector,
    Ga4Connector.code: Ga4Connector,
    GoogleBusinessConnector.code: GoogleBusinessConnector,
    YandexBusinessConnector.code: YandexBusinessConnector,
    PageSpeedConnector.code: PageSpeedConnector,
}

# Источники, представленные в интерфейсе настроек (serp — отдельный конвейер парсера)
SOURCE_META = [
    {"code": "gsc", "name": "Google Search Console", "optional": False, "warning": ""},
    {"code": "ya_wm", "name": "Яндекс.Вебмастер", "optional": False, "warning": ""},
    {"code": "metrika", "name": "Яндекс.Метрика", "optional": False, "warning": ""},
    {"code": "gbp", "name": "Google Business Profile", "optional": False, "warning": ""},
    {"code": "ya_business", "name": "Яндекс.Бизнес", "optional": False, "warning": ""},
    {"code": "serp", "name": "SERP-парсер (позиции + ИИ-блоки)", "optional": False, "warning": ""},
    {"code": "crux", "name": "PageSpeed Insights / CrUX", "optional": False, "warning": ""},
    {"code": "ga4", "name": "Google Analytics 4", "optional": True, "warning": GA4_WARNING},
]

# Источники, включённые по умолчанию при создании проекта (GA4 — отключён)
DEFAULT_ENABLED = {m["code"] for m in SOURCE_META if not m["optional"]}
