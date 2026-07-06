"""Формирование признаков для прогнозной модели позиций (раздел 2.2 ВКР).

Вектор признаков x(q, t): лаги позиций за предыдущие недели, скользящие
средние, приращения, признаки сезонности и календарные признаки.
"""
import numpy as np
import pandas as pd

LAGS = (1, 2, 3, 4)
ROLLING_WINDOWS = (4, 8)


def build_features(series: pd.DataFrame, horizon_weeks: int) -> pd.DataFrame:
    """series: DataFrame с колонками [keyword_id, week (datetime), position].

    Возвращает DataFrame признаков с целевой переменной target —
    позицией через horizon_weeks недель.
    """
    frames = []
    for kid, grp in series.sort_values("week").groupby("keyword_id"):
        g = grp.set_index("week").resample("W").mean(numeric_only=True)
        g["position"] = g["position"].interpolate(limit=2)
        f = pd.DataFrame(index=g.index)
        f["keyword_id"] = kid
        f["position"] = g["position"]

        for lag in LAGS:
            f[f"lag_{lag}"] = g["position"].shift(lag)
        for w in ROLLING_WINDOWS:
            f[f"roll_mean_{w}"] = g["position"].rolling(w, min_periods=2).mean()
            f[f"roll_std_{w}"] = g["position"].rolling(w, min_periods=2).std()
        f["diff_1"] = g["position"].diff()

        # Календарные признаки и сезонность (годовой цикл)
        week_of_year = f.index.isocalendar().week.astype(float)
        f["week_sin"] = np.sin(2 * np.pi * week_of_year / 52.0)
        f["week_cos"] = np.cos(2 * np.pi * week_of_year / 52.0)
        f["month"] = f.index.month

        f["target"] = g["position"].shift(-horizon_weeks)
        frames.append(f)

    out = pd.concat(frames).reset_index().rename(columns={"index": "week"})
    return out


FEATURE_COLUMNS = (
    [f"lag_{lag}" for lag in LAGS]
    + [f"roll_mean_{w}" for w in ROLLING_WINDOWS]
    + [f"roll_std_{w}" for w in ROLLING_WINDOWS]
    + ["diff_1", "week_sin", "week_cos", "month", "position"]
)
