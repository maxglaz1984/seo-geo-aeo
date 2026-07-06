"""Коннекторы карточек организаций: Google Business Profile и Яндекс.Бизнес.

Получают: полноту карточки (NAP), отзывы (рейтинг — вещественное число,
счётчики действий — целые, отзывы — вложенные объекты), целевые действия.
"""
from datetime import date, datetime, timezone

import httpx

from app.connectors.base import BaseConnector, FactRow, PermanentSourceError

GBP_API = "https://mybusinessbusinessinformation.googleapis.com/v1"
TOKEN_URL = "https://oauth2.googleapis.com/token"

# Атрибуты карточки, обязательные для 100 % NAP-консистентности
NAP_FIELDS = ("title", "phoneNumbers", "storefrontAddress", "websiteUri",
              "regularHours", "categories", "profile")


class GoogleBusinessConnector(BaseConnector):
    code = "gbp"
    name = "Google Business Profile"
    paradigm = "geo"

    def authenticate(self) -> None:
        creds = self.credentials
        if not creds.get("refresh_token"):
            raise PermanentSourceError("gbp: не настроен OAuth refresh-токен")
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
        location = self.credentials["location_id"]
        card = self._request("GET", f"{GBP_API}/{location}",
                             params={"readMask": ",".join(NAP_FIELDS)}).json()
        return {"card": card}

    def transform(self, raw: dict) -> list[FactRow]:
        ts = datetime.now(timezone.utc)
        card = raw["card"]
        filled = sum(1 for f in NAP_FIELDS if card.get(f))
        completeness = 100.0 * filled / len(NAP_FIELDS)
        common = dict(project_id=self.project_id, source=self.code, engine="google", ts=ts)
        return [FactRow(metric_code="nap_completeness", value=completeness, **common)]


class YandexBusinessConnector(BaseConnector):
    """Яндекс.Бизнес: карточка, отзывы, целевые действия (звонки, маршруты)."""

    code = "ya_business"
    name = "Яндекс.Бизнес"
    paradigm = "geo"

    API_BASE = "https://api.partner.market.yandex.ru"  # партнёрский шлюз; фактический URL задаётся в credentials

    def authenticate(self) -> None:
        token = self.credentials.get("oauth_token")
        if not token:
            raise PermanentSourceError("ya_business: не настроен OAuth-токен Яндекс ID")
        self._client = httpx.Client(headers={"Authorization": f"OAuth {token}"}, timeout=60)

    def fetch(self, date_from: date, date_to: date) -> dict:
        base = self.credentials.get("api_base", self.API_BASE)
        company_id = self.credentials["company_id"]
        card = self._request("GET", f"{base}/companies/{company_id}").json()
        reviews = self._request("GET", f"{base}/companies/{company_id}/reviews").json()
        actions = self._request("GET", f"{base}/companies/{company_id}/stats", params={
            "date_from": date_from.isoformat(), "date_to": date_to.isoformat(),
        }).json()
        return {"card": card, "reviews": reviews, "actions": actions}

    def transform(self, raw: dict) -> list[FactRow]:
        ts = datetime.now(timezone.utc)
        common = dict(project_id=self.project_id, source=self.code, engine="yandex", ts=ts)
        facts: list[FactRow] = []

        card = raw["card"]
        required = ("name", "address", "phone", "site", "work_hours", "rubrics")
        filled = sum(1 for f in required if card.get(f))
        facts.append(FactRow(metric_code="nap_completeness", value=100.0 * filled / len(required), **common))

        reviews = raw["reviews"]
        if reviews.get("rating") is not None:
            facts.append(FactRow(metric_code="reviews_rating", value=float(reviews["rating"]),
                                 meta={"count": int(reviews.get("count", 0))}, **common))

        actions = raw["actions"]
        total_actions = int(actions.get("calls", 0)) + int(actions.get("routes", 0)) + int(actions.get("site_clicks", 0))
        facts.append(FactRow(metric_code="card_actions", value=float(total_actions), **common))
        return facts
