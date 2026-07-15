"""Коннектор PageSpeed Insights / CrUX API — метрики Core Web Vitals.

CrUX возвращает для каждой метрики гистограмму распределения и значение
75-го перцентиля; система использует перцентиль как нормативную величину
(пороги web.dev: LCP ≤ 2,5 c; INP ≤ 200 мс; CLS ≤ 0,1),
а гистограмму — для детализации. При недоступности CrUX выполняется
fallback на синтетические измерения PageSpeed Insights (сценарий прецедента, приложение 6, таблица П.6).
"""
from datetime import date, datetime, timezone

import httpx
from pydantic import BaseModel

from app.connectors.base import BaseConnector, FactRow, TransientSourceError

CRUX_URL = "https://chromeuxreport.googleapis.com/v1/records:queryRecord"
PSI_URL = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"

CWV_THRESHOLDS = {"lcp": 2.5, "inp": 200.0, "cls": 0.1}


class CruxMetricSchema(BaseModel):
    """Метрика CrUX: гистограмма и 75-й перцентиль."""

    histogram: list[dict] = []
    percentiles: dict


class PageSpeedConnector(BaseConnector):
    code = "crux"
    name = "PageSpeed Insights / CrUX"
    paradigm = "tech"

    def authenticate(self) -> None:
        # Работа по API-ключу (допускается PSI/CrUX) — ключ передаётся параметром запроса
        self._client = httpx.Client(timeout=90)

    def fetch(self, date_from: date, date_to: date) -> dict:
        origin = f"https://{self.credentials['domain']}"
        api_key = self.credentials.get("api_key", "")
        results = {}
        for form_factor in ("PHONE", "DESKTOP"):
            try:
                resp = self._request("POST", f"{CRUX_URL}?key={api_key}", json={
                    "origin": origin,
                    "formFactor": form_factor,
                    "metrics": ["largest_contentful_paint", "interaction_to_next_paint",
                                "cumulative_layout_shift", "first_contentful_paint",
                                "experimental_time_to_first_byte"],
                })
                results[form_factor] = {"source": "crux", "data": resp.json()}
            except TransientSourceError:
                # Fallback: синтетические измерения PageSpeed Insights
                resp = self._request("GET", PSI_URL, params={
                    "url": origin, "key": api_key,
                    "strategy": "mobile" if form_factor == "PHONE" else "desktop",
                })
                results[form_factor] = {"source": "psi_synthetic", "data": resp.json()}
        return results

    def transform(self, raw: dict) -> list[FactRow]:
        ts = datetime.now(timezone.utc)
        facts: list[FactRow] = []
        for form_factor, payload in raw.items():
            strategy = "mobile" if form_factor == "PHONE" else "desktop"
            meta = {"strategy": strategy, "synthetic": payload["source"] != "crux"}
            common = dict(project_id=self.project_id, source=self.code, ts=ts, meta=meta)

            if payload["source"] == "crux":
                metrics = payload["data"].get("record", {}).get("metrics", {})
                mapping = {
                    "largest_contentful_paint": ("lcp", 0.001),  # мс → с
                    "interaction_to_next_paint": ("inp", 1.0),
                    "cumulative_layout_shift": ("cls", 1.0),
                    "first_contentful_paint": ("fcp", 0.001),
                    "experimental_time_to_first_byte": ("ttfb", 1.0),
                }
                for crux_code, (code, factor) in mapping.items():
                    if crux_code in metrics:
                        m = CruxMetricSchema.model_validate(metrics[crux_code])
                        p75 = float(m.percentiles["p75"])
                        facts.append(FactRow(metric_code=code, value=p75 * factor, **common))
            else:
                audits = payload["data"].get("lighthouseResult", {}).get("audits", {})
                mapping = {"largest-contentful-paint": ("lcp", 0.001),
                           "cumulative-layout-shift": ("cls", 1.0),
                           "first-contentful-paint": ("fcp", 0.001),
                           "server-response-time": ("ttfb", 1.0)}
                for audit_code, (code, factor) in mapping.items():
                    if audit_code in audits and audits[audit_code].get("numericValue") is not None:
                        facts.append(FactRow(metric_code=code,
                                             value=float(audits[audit_code]["numericValue"]) * factor,
                                             **common))
        return facts
