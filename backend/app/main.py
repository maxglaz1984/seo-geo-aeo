"""Точка входа FastAPI-приложения.

Документация OpenAPI генерируется автоматически (/docs, /openapi.json).
Версионирование контракта — префикс /api/v1.
"""
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import analytics, auth, projects, recommendations
from app.config import settings

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(
    title=settings.app_name,
    description=(
        "Информационная система анализа и оптимизации SEO/GEO/AEO-показателей "
        "веб-сайтов: мониторинг позиций, локального присутствия и цитирования "
        "в генеративных ответах (Google AI Overviews, Яндекс Нейро), "
        "интегральный индекс видимости VVI, ML-прогноз позиций и рекомендации."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.debug else [],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix=settings.api_v1_prefix)
app.include_router(projects.router, prefix=settings.api_v1_prefix)
app.include_router(analytics.router, prefix=settings.api_v1_prefix)
app.include_router(recommendations.router, prefix=settings.api_v1_prefix)


@app.get("/health", tags=["service"])
def health():
    return {"status": "ok"}
