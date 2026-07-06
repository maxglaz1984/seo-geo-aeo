"""Конфигурация приложения (переменные окружения, .env)."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "SEO/GEO/AEO Visibility System"
    api_v1_prefix: str = "/api/v1"
    debug: bool = False

    # PostgreSQL — метаданные проектов, пользователи, каталог KPI
    database_url: str = "postgresql+psycopg2://vvi:vvi@localhost:5432/vvi"

    # ClickHouse — временные ряды метрик (опционально, для пилота допустим Postgres)
    clickhouse_enabled: bool = False
    clickhouse_host: str = "localhost"
    clickhouse_port: int = 8123
    clickhouse_db: str = "vvi"
    clickhouse_user: str = "default"
    clickhouse_password: str = ""

    # Redis — брокер Celery и кэш
    redis_url: str = "redis://localhost:6379/0"

    # Безопасность
    secret_key: str = "change-me-in-production"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 14
    jwt_algorithm: str = "HS256"

    # Параметры модели VVI по умолчанию
    vvi_threshold: float = 60.0      # V* — порог индекса
    vvi_max_drop: float = 2.0        # δ — допустимое снижение за период

    # Прогноз
    forecast_horizon_weeks: int = 4  # горизонт 4–8 недель

    # Внешние API (заполняются в .env)
    google_api_key: str = ""         # PageSpeed Insights / CrUX
    serp_parser_proxies: str = ""    # список прокси через запятую
    serp_requests_per_hour: int = 500


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
