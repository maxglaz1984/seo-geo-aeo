"""Тесты правил формирования и приоритизации рекомендаций (раздел 2.6 ВКР)."""
from app.recommender.engine import generate_recommendations

WEIGHTS = {"seo": 0.4, "tech": 0.2, "geo": 0.2, "aeo": 0.2}


def test_deviated_metric_produces_recommendation():
    drafts = generate_recommendations({"lcp": 4.5}, WEIGHTS)
    assert any(d.metric_code == "lcp" for d in drafts)
    lcp = next(d for d in drafts if d.metric_code == "lcp")
    assert lcp.group == "tech"
    assert "LCP" in lcp.title


def test_good_metric_produces_no_recommendation():
    drafts = generate_recommendations({"lcp": 1.0}, WEIGHTS)
    assert not any(d.metric_code == "lcp" for d in drafts)


def test_priority_formula():
    """Приоритет = эффект × уверенность / трудоёмкость."""
    drafts = generate_recommendations({"lcp": 4.5}, WEIGHTS)
    d = next(x for x in drafts if x.metric_code == "lcp")
    assert d.priority == round(d.expected_effect * d.confidence / d.effort, 3)


def test_forecast_confirmation_raises_confidence():
    base = generate_recommendations({"avg_position": 30.0}, WEIGHTS)
    confirmed = generate_recommendations({"avg_position": 30.0}, WEIGHTS,
                                         forecast_worsening={"avg_position"},
                                         persistent_codes={"avg_position"})
    d0 = next(x for x in base if x.metric_code == "avg_position")
    d1 = next(x for x in confirmed if x.metric_code == "avg_position")
    # Единичный выброс без подтверждения получает более низкий приоритет
    assert d1.confidence > d0.confidence
    assert d1.priority > d0.priority


def test_explanation_contains_fact_and_target():
    drafts = generate_recommendations({"reviews_rating": 3.2}, WEIGHTS)
    d = next(x for x in drafts if x.metric_code == "reviews_rating")
    assert "3.2" in d.description and "4.5" in d.description


def test_sorted_by_priority_desc():
    drafts = generate_recommendations(
        {"lcp": 5.0, "avg_position": 40.0, "nap_completeness": 30.0}, WEIGHTS)
    priorities = [d.priority for d in drafts]
    assert priorities == sorted(priorities, reverse=True)
