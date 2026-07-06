"""Коннектор Google Search Console (Search Analytics API).

Получает: запросы, показы, клики, CTR, позиции. Аутентификация — OAuth 2.0
(сервисный аккаунт либо refresh-токен, область доступа «только чтение»).
Пагинация — параметр startRow при лимите 25 000 строк на ответ.
"""
from datetime import date
from typing import Any

import httpx
from pydantic import BaseModel, Field

from app.connectors.base import BaseConnector, FactRow, PermanentSourceError

API_URL = "https://searchconsole.googleapis.com/webmasters/v3/sites/{site}/searchAnalytics/query"
TOKEN_URL = "https://oauth2.googleapis.com/token"
PAGE_SIZE = 25000


class GscRowSchema(BaseModel):
    """Строгая pydantic-схема строки ответа Search Analytics (валидация на границе системы)."""

    keys: list[str]
    clicks: int
    impressions: int
    ctr: float = Field(ge=0, le=1)
    position: float = Field(gt=0)


class GscConnector(BaseConnector):
    code = "gsc"
    name = "Google Search Console"
    paradigm = "seo"

    def authenticate(self) -> None:
        creds = self.credentials
        if not creds.get("refresh_token"):
            raise PermanentSourceError("gsc: не настроен OAuth refresh-токен")
        resp = httpx.post(TOKEN_URL, data={
            "client_id": creds["client_id"],
            "client_secret": creds["client_secret"],
            "refresh_token": creds["refresh_token"],
            "grant_type": "refresh_token",
        }, timeout=30)
        resp.raise_for_status()
        access_token = resp.json()["access_token"]
        self._client = httpx.Client(headers={"Authorization": f"Bearer {access_token}"}, timeout=60)

    def fetch(self, date_from: date, date_to: date) -> list[dict]:
        site = self.credentials["site_url"]
        rows: list[dict] = []
        start_row = 0
        while True:
            resp = self._request("POST", API_URL.format(site=site), json={
                "startDate": date_from.isoformat(),
                "endDate": date_to.isoformat(),
                "dimensions": ["query", "page", "date"],
                "rowLimit": PAGE_SIZE,
                "startRow": start_row,
            })
            batch = resp.json().get("rows", [])
            rows.extend(batch)
            if len(batch) < PAGE_SIZE:
                break
            start_row += PAGE_SIZE
        return rows

    def transform(self, raw: list[dict]) -> list[FactRow]:
        facts: list[FactRow] = []
        daily: dict[str, dict] = {}
        for item in raw:
            row = GscRowSchema.model_validate(item)  # несоответствие схемы — контролируемая ошибка
            day = row.keys[2]
            agg = daily.setdefault(day, {"clicks": 0, "impressions": 0, "pos_sum": 0.0, "n": 0})
            agg["clicks"] += row.clicks
            agg["impressions"] += row.impressions
            agg["pos_sum"] += row.position
            agg["n"] += 1
        for day, agg in daily.items():
            ts = self.day_ts(date.fromisoformat(day))
            common: dict[str, Any] = dict(project_id=self.project_id, source=self.code,
                                          engine="google", ts=ts)
            facts.append(FactRow(metric_code="organic_clicks", value=agg["clicks"], **common))
            facts.append(FactRow(metric_code="organic_impressions", value=agg["impressions"], **common))
            if agg["impressions"]:
                facts.append(FactRow(metric_code="organic_ctr",
                                     value=100.0 * agg["clicks"] / agg["impressions"], **common))
            if agg["n"]:
                facts.append(FactRow(metric_code="avg_position", value=agg["pos_sum"] / agg["n"], **common))
        return facts
