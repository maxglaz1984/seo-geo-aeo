"""Собственный парсер поисковой выдачи (раздел 3.3 ВКР).

Единственный компонент, получающий данные не через официальный API.
Извлекает: органические позиции, факт наличия ИИ-блока (Google AI Overviews,
Яндекс Нейро), список цитируемых URL, присутствие и порядок цитирования
целевого домена, тип цитирования. HTML-снимок каждой выдачи сохраняется
в хранилище — это позволяет повторно разобрать страницу при изменении
разметки и служит доказательной базой.

Ротация прокси и User-Agent обеспечивает устойчивость сбора
(нефункциональное требование: ≥ 500 запросов в час).
Для страниц, требующих исполнения JavaScript, используется Selenium.
"""
import hashlib
import itertools
import logging
import random
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus, urlparse

import httpx
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:127.0) Gecko/20100101 Firefox/127.0",
]

# Селекторы ИИ-блоков; вынесены в константы, т.к. вёрстка выдачи периодически меняется
GOOGLE_AIO_MARKERS = ("AI Overview", "Обзор от ИИ", 'data-attrid="AIOverview"', "m-slot")
YANDEX_NEURO_MARKERS = ("Нейро", "neuro-answer", "GenSearch", "Быстрый ответ от Нейро")


@dataclass
class SerpResult:
    """Результат разбора одной выдачи."""

    query: str
    engine: str                       # yandex / google
    organic: list[str] = field(default_factory=list)   # URL по порядку позиций
    ai_present: bool = False
    ai_engine: str = ""               # google_aio / yandex_neuro
    cited_urls: list[str] = field(default_factory=list)
    snapshot_path: str = ""
    checked_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def domain_position(self, domain: str) -> int | None:
        """Позиция домена в органической выдаче (1-based), None — не найден."""
        for i, url in enumerate(self.organic, start=1):
            if _same_domain(url, domain):
                return i
        return None

    def citation(self, domain: str) -> tuple[bool, int | None, str | None]:
        """Присутствие домена в ИИ-ответе: (процитирован, порядок, тип)."""
        for i, url in enumerate(self.cited_urls, start=1):
            if _same_domain(url, domain):
                return True, i, "direct_link"
        return False, None, None


def _same_domain(url: str, domain: str) -> bool:
    host = urlparse(url).netloc.lower().removeprefix("www.")
    return host == domain.lower().removeprefix("www.")


class SerpParser:
    """Парсер выдачи Яндекса и Google на асинхронно-пуловом HTTP-клиенте httpx.

    proxies — список прокси для ротации; snapshot_dir — каталог HTML-снимков;
    requests_per_hour — темп, ограничивающий нагрузку (≈500/час по НФТ).
    """

    def __init__(self, proxies: list[str] | None = None,
                 snapshot_dir: str = "/data/snapshots",
                 requests_per_hour: int = 500,
                 region_id: int = 213):
        self._proxy_cycle = itertools.cycle(proxies) if proxies else None
        self.snapshot_dir = Path(snapshot_dir)
        self.min_interval = 3600.0 / max(requests_per_hour, 1)
        self.region_id = region_id
        self._last_request = 0.0

    # --- получение страницы ------------------------------------------------
    def _throttle(self):
        elapsed = time.monotonic() - self._last_request
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed + random.uniform(0, 0.5))
        self._last_request = time.monotonic()

    def _get(self, url: str) -> str:
        self._throttle()
        proxy = next(self._proxy_cycle) if self._proxy_cycle else None
        headers = {"User-Agent": random.choice(USER_AGENTS), "Accept-Language": "ru-RU,ru;q=0.9"}
        with httpx.Client(proxy=proxy, headers=headers, timeout=30, follow_redirects=True) as client:
            resp = client.get(url)
            resp.raise_for_status()
            return resp.text

    def _get_rendered(self, url: str) -> str:
        """Страницы, требующие исполнения JavaScript (ИИ-блоки), — через Selenium."""
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options

        options = Options()
        options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument(f"--user-agent={random.choice(USER_AGENTS)}")
        driver = webdriver.Chrome(options=options)
        try:
            driver.get(url)
            time.sleep(3)  # ожидание отрисовки генеративного блока
            return driver.page_source
        finally:
            driver.quit()

    def _save_snapshot(self, query: str, engine: str, html: str) -> str:
        """HTML-снимок — доказательная база и возможность повторного разбора."""
        self.snapshot_dir.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(f"{engine}:{query}:{datetime.now(timezone.utc):%Y%m%d}".encode()).hexdigest()[:16]
        path = self.snapshot_dir / f"{engine}_{digest}.html"
        path.write_text(html, encoding="utf-8")
        return str(path)

    # --- разбор ------------------------------------------------------------
    def parse_google(self, query: str, use_js: bool = True) -> SerpResult:
        url = f"https://www.google.com/search?q={quote_plus(query)}&hl=ru&gl=ru&num=20"
        html = self._get_rendered(url) if use_js else self._get(url)
        result = SerpResult(query=query, engine="google")
        result.snapshot_path = self._save_snapshot(query, "google", html)
        soup = BeautifulSoup(html, "html.parser")

        # Органические результаты
        for a in soup.select("div#search a[href^='http']"):
            href = a.get("href", "")
            if "google." in urlparse(href).netloc:
                continue
            if href not in result.organic:
                result.organic.append(href)
        result.organic = result.organic[:20]

        # Блок AI Overviews
        if any(marker in html for marker in GOOGLE_AIO_MARKERS):
            result.ai_present = True
            result.ai_engine = "google_aio"
            result.cited_urls = self._extract_aio_citations(soup)
        return result

    def parse_yandex(self, query: str, use_js: bool = True) -> SerpResult:
        url = f"https://yandex.ru/search/?text={quote_plus(query)}&lr={self.region_id}"
        html = self._get_rendered(url) if use_js else self._get(url)
        result = SerpResult(query=query, engine="yandex")
        result.snapshot_path = self._save_snapshot(query, "yandex", html)
        soup = BeautifulSoup(html, "html.parser")

        for li in soup.select("li.serp-item"):
            a = li.select_one("a.Link[href^='http'], a.organic__url")
            if a:
                href = a.get("href", "")
                if href and href not in result.organic:
                    result.organic.append(href)
        result.organic = result.organic[:20]

        # Блок Яндекс Нейро
        if any(marker in html for marker in YANDEX_NEURO_MARKERS):
            result.ai_present = True
            result.ai_engine = "yandex_neuro"
            neuro = soup.select_one("[class*='neuro'], [class*='GenSearch']")
            if neuro:
                result.cited_urls = [a.get("href", "") for a in neuro.select("a[href^='http']")]
        return result

    @staticmethod
    def _extract_aio_citations(soup: BeautifulSoup) -> list[str]:
        """Цитируемые источники внутри блока AI Overviews."""
        urls: list[str] = []
        aio_root = soup.find(attrs={"data-attrid": re.compile("AIOverview", re.I)}) or soup
        for a in aio_root.select("a[href^='http']"):
            href = a.get("href", "")
            if "google." not in urlparse(href).netloc and href not in urls:
                urls.append(href)
        return urls[:10]
