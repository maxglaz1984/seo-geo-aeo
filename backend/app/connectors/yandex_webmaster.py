"""Коннектор Яндекс.Вебмастер (REST API).

Получает: запросы, позиции, состояние индексирования. Аутентификация —
OAuth-токен платформы Яндекс ID (минимально достаточные права).
Даты источника — в формате ISO 8601.
"""
from datetime import date, datetime, timezone

import httpx
from pydantic import BaseModel

from app.connectors.base import BaseConnector, FactRow, PermanentSourceError

API_BASE = "https://api.webmaster.yandex.net/v4"


class QueryStatSchema(BaseModel):
    query_text: str
    total_shows: int = 0
    total_clicks: int = 0
    avg_show_position: float | None = None


class YandexWebmasterConnector(BaseConnector):
    code = "ya_wm"
    name = "Яндекс.Вебмастер"
    paradigm = "seo"

    def authenticate(self) -> None:
        token = self.credentials.get("oauth_token")
        if not token:
            raise PermanentSourceError("ya_wm: не настроен OAuth-токен Яндекс ID")
        self._client = httpx.Client(headers={"Authorization": f"OAuth {token}"}, timeout=60)

    def fetch(self, date_from: date, date_to: date) -> dict:
        user_id = self.credentials["user_id"]
        host_id = self.credentials["host_id"]
        popular = self._request(
            "GET",
            f"{API_BASE}/user/{user_id}/hosts/{host_id}/search-queries/popular",
            params={
                "order_by": "TOTAL_SHOWS",
                "query_indicator": ["TOTAL_SHOWS", "TOTAL_CLICKS", "AVG_SHOW_POSITION"],
                "date_from": date_from.isoformat(),
                "date_to": date_to.isoformat(),
            },
        ).json()
        summary = self._request(
            "GET", f"{API_BASE}/user/{user_id}/hosts/{host_id}/summary"
        ).json()
        return {"popular": popular, "summary": summary}

    def transform(self, raw: dict) -> list[FactRow]:
        ts = datetime.now(timezone.utc)
        facts: list[FactRow] = []

        queries = raw["popular"].get("queries", [])
        positions = []
        shows_total, clicks_total = 0, 0
        for q in queries:
            indicators = q.get("indicators", {})
            row = QueryStatSchema(
                query_text=q.get("query_text", ""),
                total_shows=int(indicators.get("TOTAL_SHOWS", 0)),
                total_clicks=int(indicators.get("TOTAL_CLICKS", 0)),
                avg_show_position=indicators.get("AVG_SHOW_POSITION"),
            )
            shows_total += row.total_shows
            clicks_total += row.total_clicks
            if row.avg_show_position is not None:
                positions.append(row.avg_show_position)

        common = dict(project_id=self.project_id, source=self.code, engine="yandex", ts=ts)
        if positions:
            facts.append(FactRow(metric_code="avg_position", value=sum(positions) / len(positions), **common))
            top10 = sum(1 for p in positions if p <= 10)
            top3 = sum(1 for p in positions if p <= 3)
            facts.append(FactRow(metric_code="top10_share", value=100.0 * top10 / len(positions), **common))
            facts.append(FactRow(metric_code="top3_share", value=100.0 * top3 / len(positions), **common))
        if shows_total:
            facts.append(FactRow(metric_code="organic_ctr", value=100.0 * clicks_total / shows_total, **common))

        indexed = raw["summary"].get("searchable_pages_count")
        if indexed is not None:
            facts.append(FactRow(metric_code="indexed_pages", value=float(indexed), **common))
        return facts
