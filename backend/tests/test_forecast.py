"""Тесты прогнозного контура: признаки, обучение, walk-forward валидация."""
import numpy as np
import pandas as pd
import pytest

from app.forecast.features import FEATURE_COLUMNS, build_features
from app.forecast.model import PositionForecaster


def make_history(n_keywords: int = 8, n_weeks: int = 30) -> pd.DataFrame:
    """Синтетическая история: тренд улучшения позиций с шумом."""
    rng = np.random.default_rng(7)
    rows = []
    weeks = pd.date_range("2026-01-05", periods=n_weeks, freq="W-MON")
    for kid in range(1, n_keywords + 1):
        base = rng.uniform(10, 40)
        for i, week in enumerate(weeks):
            pos = max(1, base - 0.4 * i + rng.normal(0, 1.5))
            rows.append({"keyword_id": kid, "week": week, "position": pos})
    return pd.DataFrame(rows)


def test_build_features_columns():
    data = build_features(make_history(), horizon_weeks=4)
    for col in FEATURE_COLUMNS + ["target", "keyword_id"]:
        assert col in data.columns


def test_target_is_future_position():
    """Целевая переменная — позиция через h недель (без утечки будущего в признаки)."""
    data = build_features(make_history(n_keywords=1), horizon_weeks=4).dropna(subset=["target"])
    row = data.iloc[10]
    future = data[data["week"] == row["week"] + pd.Timedelta(weeks=4)]
    assert not future.empty
    assert row["target"] == pytest.approx(future.iloc[0]["position"])


def test_fit_predict():
    history = make_history()
    forecaster = PositionForecaster(horizon_weeks=4)
    forecaster.fit(history)
    pred = forecaster.predict(history)
    assert len(pred) == history["keyword_id"].nunique()
    assert (pred["predicted_position"] >= 1).all()
    assert (pred["predicted_position"] <= 101).all()


def test_walk_forward_beats_naive_on_trended_data():
    """На данных с трендом модель должна превосходить наивный прогноз «без изменений»."""
    forecaster = PositionForecaster(horizon_weeks=4)
    quality = forecaster.validate_walk_forward(make_history(n_keywords=12, n_weeks=40))
    assert quality.mae < quality.mae_naive
    assert quality.rmse < quality.rmse_naive
    assert quality.improvement_pct > 0


def test_insufficient_history_raises():
    small = make_history(n_keywords=1, n_weeks=6)
    forecaster = PositionForecaster(horizon_weeks=4)
    with pytest.raises(ValueError):
        forecaster.fit(small)
