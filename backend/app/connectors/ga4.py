"""Опциональный коннектор Google Analytics 4 (Data API).

По правовым соображениям (раздел 1.2.2 ВКР) поставляется ОТКЛЮЧЁННЫМ:
использование зарубежного счётчика образует трансграничную передачу
персональных данных и требует предварительного уведомления Роскомнадзора
(152-ФЗ). Решение о включении и вытекающие обязанности — на стороне
оператора персональных данных.

Особенность источника: значения всех метрик возвращаются строками
и требуют явного приведения к числовым типам.
"""
from datetime import date

import httpx

from app.connectors.base import BaseConnector, FactRow, PermanentSourceError

API_URL = "https://analyticsdata.googleapis.com/v1beta/properties/{property_id}:runReport"
TOKEN_URL = "https://oauth2.googleapis.com/token"

LEGAL_WARNING = (
    "Использование Google Analytics 4 образует трансграничную передачу персональных данных "
    "и требует предварительного уведомления Роскомнадзора (152-ФЗ). "
    "Ответственность лежит на операторе персональных данных."
)


class Ga4Connector(BaseConnector):
    code = "ga4"
    name = "Google Analytics 4 (опционально)"
    paradigm = "seo"
    optional = True  # по умолчанию отключён

    def authenticate(self) -> None:
        creds = self.credentials
        if not creds.get("refresh_token"):
            raise PermanentSourceError("ga4: не настроен OAuth refresh-токен")
        resp = httpx.post(TOKEN_URL, data={
            "client_id": creds["client_id"],
            "client_secret": creds["client_secret"],
            "refresh_token": creds["refresh_token"],
            "grant_type": "refresh_token",
        }, timeout=30)
        resp.raise_for_status()
        self._client = httpx.Client(
            headers={"Authorization": f"Bearer {resp.json()['access_token']}"}, timeout=60
        )

    def fetch(self, date_from: date, date_to: date) -> dict:
        resp = self._request("POST", API_URL.format(property_id=self.credentials["property_id"]), json={
            "dateRanges": [{"startDate": date_from.isoformat(), "endDate": date_to.isoformat()}],
            "dimensions": [{"name": "date"}, {"name": "sessionDefaultChannelGroup"}],
            "metrics": [{"name": "sessions"}],
        })
        return resp.json()

    def transform(self, raw: dict) -> list[FactRow]:
        facts: list[FactRow] = []
        for row in raw.get("rows", []):
            channel = row["dimensionValues"][1]["value"]
            if channel != "Organic Search":
                continue
            day = row["dimensionValues"][0]["value"]  # YYYYMMDD
            ts = self.day_ts(date(int(day[:4]), int(day[4:6]), int(day[6:8])))
            sessions = float(row["metricValues"][0]["value"])  # строка → число (особенность GA4)
            facts.append(FactRow(project_id=self.project_id, source=self.code,
                                 metric_code="organic_traffic", ts=ts, value=sessions))
        return facts
