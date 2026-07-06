"""Коннектор Яндекс.Метрика (Reporting API) — базовый источник поведенческой
статистики (проектное решение раздела 1.2.2 ВКР).

Ответ источника — массивы data с раздельными списками измерений и метрик.
"""
from datetime import date

import httpx
from pydantic import BaseModel

from app.connectors.base import BaseConnector, FactRow, PermanentSourceError

API_URL = "https://api-metrika.yandex.net/stat/v1/data"


class MetrikaRowSchema(BaseModel):
    dimensions: list[dict]
    metrics: list[float]


class YandexMetrikaConnector(BaseConnector):
    code = "metrika"
    name = "Яндекс.Метрика"
    paradigm = "seo"

    def authenticate(self) -> None:
        token = self.credentials.get("oauth_token")
        if not token:
            raise PermanentSourceError("metrika: не настроен OAuth-токен Яндекс ID")
        self._client = httpx.Client(headers={"Authorization": f"OAuth {token}"}, timeout=60)

    def fetch(self, date_from: date, date_to: date) -> dict:
        resp = self._request("GET", API_URL, params={
            "ids": self.credentials["counter_id"],
            "date1": date_from.isoformat(),
            "date2": date_to.isoformat(),
            "metrics": "ym:s:visits,ym:s:bounceRate,ym:s:pageDepth,ym:s:avgVisitDurationSeconds",
            "dimensions": "ym:s:date,ym:s:lastSearchEngineRoot",
            "filters": "ym:s:lastTrafficSource=='organic'",
            "limit": 10000,
        })
        return resp.json()

    def transform(self, raw: dict) -> list[FactRow]:
        facts: list[FactRow] = []
        daily: dict[tuple[str, str], float] = {}
        for item in raw.get("data", []):
            row = MetrikaRowSchema.model_validate(item)
            day = row.dimensions[0].get("name", "")
            engine = (row.dimensions[1].get("id") or "").lower()
            engine = "yandex" if "yandex" in engine else ("google" if "google" in engine else "")
            daily[(day, engine)] = daily.get((day, engine), 0.0) + row.metrics[0]

        for (day, engine), visits in daily.items():
            facts.append(FactRow(
                project_id=self.project_id, source=self.code, metric_code="organic_traffic",
                engine=engine, ts=self.day_ts(date.fromisoformat(day)), value=visits,
            ))
        return facts
