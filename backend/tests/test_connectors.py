"""Интеграционные тесты коннекторов на сохранённых образцах ответов внешних API
(выполняются без обращения к реальным сервисам — раздел 3.2 ВКР).
"""
from datetime import date

import pytest
from pydantic import ValidationError

from app.connectors.gsc import GscConnector, GscRowSchema
from app.connectors.pagespeed import PageSpeedConnector
from app.connectors.serp_parser import SerpResult

GSC_SAMPLE = [
    {"keys": ["купить кофемашину", "https://shop-example.ru/catalog/", "2026-06-30"],
     "clicks": 42, "impressions": 1200, "ctr": 0.035, "position": 6.4},
    {"keys": ["кофемашина delonghi", "https://shop-example.ru/delonghi/", "2026-06-30"],
     "clicks": 18, "impressions": 900, "ctr": 0.02, "position": 9.1},
]

CRUX_SAMPLE = {
    "PHONE": {"source": "crux", "data": {"record": {"metrics": {
        "largest_contentful_paint": {"histogram": [], "percentiles": {"p75": 2400}},
        "interaction_to_next_paint": {"histogram": [], "percentiles": {"p75": 190}},
        "cumulative_layout_shift": {"histogram": [], "percentiles": {"p75": "0.08"}},
    }}}},
}


def test_gsc_transform_aggregates_daily():
    connector = GscConnector(project_id=1)
    facts = connector.transform(GSC_SAMPLE)
    codes = {f.metric_code for f in facts}
    assert {"organic_clicks", "organic_impressions", "organic_ctr", "avg_position"} <= codes
    clicks = next(f for f in facts if f.metric_code == "organic_clicks")
    assert clicks.value == 60  # 42 + 18
    assert clicks.engine == "google"


def test_gsc_schema_rejects_malformed_response():
    """Изменение схемы источника — контролируемая ошибка валидации на границе системы."""
    with pytest.raises(ValidationError):
        GscRowSchema.model_validate({"keys": ["q", "p", "2026-06-30"],
                                     "clicks": "не число", "impressions": 1,
                                     "ctr": 0.1, "position": 1.0})


def test_crux_transform_uses_p75():
    connector = PageSpeedConnector(project_id=1)
    facts = connector.transform(CRUX_SAMPLE)
    by_code = {f.metric_code: f for f in facts}
    assert by_code["lcp"].value == pytest.approx(2.4)   # мс → с
    assert by_code["inp"].value == pytest.approx(190)
    assert by_code["cls"].value == pytest.approx(0.08)
    assert by_code["lcp"].meta["strategy"] == "mobile"


def test_serp_result_domain_position_and_citation():
    result = SerpResult(query="кофемашина", engine="google",
                        organic=["https://competitor.ru/x", "https://www.shop-example.ru/catalog/"],
                        ai_present=True, ai_engine="google_aio",
                        cited_urls=["https://wiki.org/a", "https://shop-example.ru/blog/"])
    assert result.domain_position("shop-example.ru") == 2
    cited, order, cite_type = result.citation("shop-example.ru")
    assert cited and order == 2 and cite_type == "direct_link"


def test_serp_result_absent_domain():
    result = SerpResult(query="q", engine="yandex", organic=["https://a.ru/", "https://b.ru/"])
    assert result.domain_position("shop-example.ru") is None
    assert result.citation("shop-example.ru") == (False, None, None)
