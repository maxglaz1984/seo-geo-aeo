"""Базовый коннектор источника данных (раздел 3.3 ВКР).

Единый жизненный цикл: authenticate → fetch → transform → load.
Политика ошибок: 429/5xx — временные, повтор с экспоненциальной задержкой
и случайным сдвигом (jitter); 4xx — постоянные, задача помечается неуспешной.
При длительной недоступности срабатывает предохранитель (circuit breaker).
"""
import logging
import random
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any

import httpx

logger = logging.getLogger(__name__)


@dataclass
class FactRow:
    """Каноническая строка «один факт — одна строка» (таблица 11 ВКР)."""

    project_id: int
    source: str
    metric_code: str
    ts: datetime
    value: float
    keyword_id: int | None = None
    url: str = ""
    region_id: int = 0
    engine: str = ""
    meta: dict = field(default_factory=dict)


class TransientSourceError(Exception):
    """Временная ошибка источника (429, 5xx, сеть) — подлежит повтору."""


class PermanentSourceError(Exception):
    """Постоянная ошибка источника (4xx) — повтор бессмыслен."""


class CircuitBreaker:
    """Предохранитель: после N подряд сбоев коннектор выводится из работы на cooldown секунд."""

    def __init__(self, max_failures: int = 5, cooldown: int = 3600):
        self.max_failures = max_failures
        self.cooldown = cooldown
        self.failures = 0
        self.opened_at: float | None = None

    @property
    def is_open(self) -> bool:
        if self.opened_at is None:
            return False
        if time.monotonic() - self.opened_at > self.cooldown:
            self.opened_at = None
            self.failures = 0
            return False
        return True

    def record_failure(self):
        self.failures += 1
        if self.failures >= self.max_failures:
            self.opened_at = time.monotonic()

    def record_success(self):
        self.failures = 0
        self.opened_at = None


class BaseConnector(ABC):
    """Базовый класс коннектора. Наследники инкапсулируют особенности конкретного API."""

    code: str = "base"
    name: str = "Базовый коннектор"
    paradigm: str = "seo"        # seo / geo / aeo / tech
    optional: bool = False       # опциональные модули (GA4) по умолчанию отключены
    max_retries: int = 4

    def __init__(self, project_id: int, credentials: dict | None = None):
        self.project_id = project_id
        self.credentials = credentials or {}
        self.breaker = CircuitBreaker()
        self._client: httpx.Client | None = None

    # --- жизненный цикл -------------------------------------------------
    @abstractmethod
    def authenticate(self) -> None:
        """Готовит HTTP-клиент с нужной схемой аутентификации."""

    @abstractmethod
    def fetch(self, date_from: date, date_to: date) -> Any:
        """Извлекает сырые данные источника за период."""

    @abstractmethod
    def transform(self, raw: Any) -> list[FactRow]:
        """Приводит сырой ответ к каноническим строкам фактов."""

    def run(self, date_from: date, date_to: date) -> list[FactRow]:
        """Полный цикл сбора. Возвращает список фактов для загрузки."""
        if self.breaker.is_open:
            logger.warning("Коннектор %s временно выведен из расписания (circuit breaker)", self.code)
            return []
        try:
            self.authenticate()
            raw = self._fetch_with_retry(date_from, date_to)
            rows = self.transform(raw)
            self.breaker.record_success()
            return rows
        except PermanentSourceError:
            logger.exception("Постоянная ошибка источника %s", self.code)
            self.breaker.record_failure()
            raise
        except TransientSourceError:
            logger.exception("Источник %s недоступен после всех повторов", self.code)
            self.breaker.record_failure()
            raise
        finally:
            if self._client is not None:
                self._client.close()
                self._client = None

    # --- служебные методы -------------------------------------------------
    def _fetch_with_retry(self, date_from: date, date_to: date) -> Any:
        delay = 1.0
        for attempt in range(1, self.max_retries + 1):
            try:
                return self.fetch(date_from, date_to)
            except TransientSourceError:
                if attempt == self.max_retries:
                    raise
                sleep_for = delay + random.uniform(0, delay / 2)  # jitter против «штормов» повторов
                logger.warning("Повтор %d для %s через %.1f с", attempt, self.code, sleep_for)
                time.sleep(sleep_for)
                delay *= 2

    def _request(self, method: str, url: str, **kwargs) -> httpx.Response:
        """HTTP-запрос с классификацией ошибок по единой политике."""
        assert self._client is not None, "authenticate() должен создать HTTP-клиент"
        try:
            resp = self._client.request(method, url, **kwargs)
        except httpx.TransportError as exc:
            raise TransientSourceError(str(exc)) from exc
        if resp.status_code == 429 or resp.status_code >= 500:
            raise TransientSourceError(f"{self.code}: HTTP {resp.status_code}")
        if resp.status_code >= 400:
            raise PermanentSourceError(f"{self.code}: HTTP {resp.status_code} — {resp.text[:200]}")
        return resp

    @staticmethod
    def day_ts(d: date) -> datetime:
        """Момент наблюдения в UTC для суточной метрики."""
        return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
