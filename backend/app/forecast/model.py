"""Прогнозирование позиций методом градиентного бустинга XGBoost (раздел 2.2 ВКР).

Качество контролируется по MAE и RMSE на отложенной выборке; для исключения
«утечки будущего» применяется скользящая (walk-forward) схема валидации:
модель обучается только на наблюдениях, предшествующих прогнозируемому периоду.
Базовая линия — наивный прогноз «позиция не изменится».
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error
from xgboost import XGBRegressor

from app.forecast.features import FEATURE_COLUMNS, build_features

XGB_PARAMS = dict(
    n_estimators=300,
    max_depth=4,
    learning_rate=0.05,
    subsample=0.9,
    colsample_bytree=0.8,
    reg_lambda=1.0,
    objective="reg:squarederror",
    n_jobs=2,
)


@dataclass
class ForecastQuality:
    mae: float
    rmse: float
    mae_naive: float
    rmse_naive: float

    @property
    def improvement_pct(self) -> float:
        """Снижение MAE относительно наивного прогноза, %."""
        return 100.0 * (self.mae_naive - self.mae) / self.mae_naive if self.mae_naive else 0.0


class PositionForecaster:
    def __init__(self, horizon_weeks: int = 4):
        self.horizon = horizon_weeks
        self.model: XGBRegressor | None = None

    def fit(self, rankings: pd.DataFrame) -> None:
        """rankings: [keyword_id, week, position] — история замеров."""
        data = build_features(rankings, self.horizon).dropna(subset=["target", "lag_1"])
        if len(data) < 30:
            raise ValueError("Недостаточно истории для обучения (нужно ≥ 30 наблюдений)")
        self.model = XGBRegressor(**XGB_PARAMS)
        self.model.fit(data[FEATURE_COLUMNS].fillna(-1), data["target"])

    def predict(self, rankings: pd.DataFrame) -> pd.DataFrame:
        """Прогноз позиций на horizon недель вперёд для последней точки каждой фразы."""
        if self.model is None:
            raise RuntimeError("Модель не обучена")
        data = build_features(rankings, self.horizon)
        last = data.sort_values("week").groupby("keyword_id").tail(1)
        preds = self.model.predict(last[FEATURE_COLUMNS].fillna(-1))
        return pd.DataFrame({
            "keyword_id": last["keyword_id"].values,
            "current_position": last["position"].values,
            "predicted_position": np.clip(np.round(preds, 1), 1, 101),
        })

    def validate_walk_forward(self, rankings: pd.DataFrame, n_splits: int = 4) -> ForecastQuality:
        """Скользящая валидация: train — всё до точки разбиения, test — следующий блок."""
        data = build_features(rankings, self.horizon).dropna(subset=["target", "lag_1"])
        weeks = np.sort(data["week"].unique())
        if len(weeks) < n_splits + 4:
            raise ValueError("Недостаточно недель истории для walk-forward валидации")

        maes, rmses, maes_naive, rmses_naive = [], [], [], []
        split_points = weeks[-n_splits:]
        for split in split_points:
            train = data[data["week"] < split]
            test = data[data["week"] == split]
            if train.empty or test.empty:
                continue
            model = XGBRegressor(**XGB_PARAMS)
            model.fit(train[FEATURE_COLUMNS].fillna(-1), train["target"])
            pred = model.predict(test[FEATURE_COLUMNS].fillna(-1))

            maes.append(mean_absolute_error(test["target"], pred))
            rmses.append(np.sqrt(mean_squared_error(test["target"], pred)))
            # Наивный базовый прогноз: позиция не изменится
            maes_naive.append(mean_absolute_error(test["target"], test["position"]))
            rmses_naive.append(np.sqrt(mean_squared_error(test["target"], test["position"])))

        return ForecastQuality(
            mae=float(np.mean(maes)), rmse=float(np.mean(rmses)),
            mae_naive=float(np.mean(maes_naive)), rmse_naive=float(np.mean(rmses_naive)),
        )
