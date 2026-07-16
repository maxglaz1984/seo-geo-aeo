"""Тесты аналитических выборок: сборка недельных значений KPI из хранилища.

Проверяется участок между хранилищем и расчётным ядром — именно здесь сырые
строки метрик превращаются в те значения, по которым считается индекс.
"""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Engine, Keyword, Metric, Project, Ranking, Role, User
from app.services.analytics import (
    dashboard_payload,
    rankings_summary,
    vvi_current,
    webvitals_summary,
    weekly_raw_values,
)


@pytest.fixture()
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def project(db):
    user = User(username="tester", email="t@example.com", hashed_password="x", role=Role.admin)
    db.add(user)
    db.flush()
    project = Project(name="Тест", domain="example.ru", owner_id=user.id,
                      vvi_weights={"seo": 0.4, "tech": 0.2, "geo": 0.2, "aeo": 0.2},
                      kpi_ranges={})
    db.add(project)
    db.commit()
    return project


def add(db, project, code, value, ts, url="", meta=None):
    db.add(Metric(project_id=project.id, source="crux", metric_code=code, ts=ts,
                  value=value, url=url, meta=meta or {}))


class TestWeeklyRawValues:
    def test_page_level_rows_excluded_from_convolution(self, db, project):
        """Постраничные замеры не смещают общесайтовое значение показателя.

        Аудит Core Web Vitals сохраняет LCP отдельных проблемных страниц строками
        с тем же кодом показателя. Они описывают конкретный URL, а не проект, и в
        свёртку попадать не должны — иначе несколько плохих страниц занижали бы
        групповой агрегат и индекс.
        """
        ts = datetime.now(timezone.utc)
        add(db, project, "lcp", 2.5, ts)                                  # общесайтовое
        add(db, project, "lcp", 6.0, ts, url="https://example.ru/cart/")  # страница
        add(db, project, "lcp", 5.5, ts, url="https://example.ru/catalog/")
        db.commit()

        weekly = weekly_raw_values(db, project.id)
        assert [v["lcp"] for v in weekly.values()] == [2.5]

    def test_values_of_one_week_are_averaged(self, db, project):
        """Замеры одной недели усредняются (мобильная и десктопная выдача)."""
        ts = datetime.now(timezone.utc)
        add(db, project, "lcp", 2.0, ts, meta={"strategy": "desktop"})
        add(db, project, "lcp", 3.0, ts, meta={"strategy": "mobile"})
        db.commit()

        weekly = weekly_raw_values(db, project.id)
        assert [v["lcp"] for v in weekly.values()] == [2.5]

    def test_companion_metrics_are_not_kpi_values(self, db, project):
        """Сопутствующие метрики собираются, но в свёртку не входят."""
        ts = datetime.now(timezone.utc)
        add(db, project, "top10_share", 60.0, ts)
        add(db, project, "top3_share", 25.0, ts)
        db.commit()

        weekly = weekly_raw_values(db, project.id)
        raw = next(iter(weekly.values()))
        assert "top10_share" in raw and "top3_share" not in raw


class TestRankingsSummary:
    def _keyword(self, db, project):
        kw = Keyword(project_id=project.id, phrase="bosch кофемашина для дома")
        db.add(kw)
        db.flush()
        return kw

    def test_rise_to_first_place_gives_negative_delta(self, db, project):
        """Подъём с 9-й позиции на 1-ю — это рост, а не падение на 8 пунктов.

        Дельта равна изменению значения позиции (pos − prev), поэтому улучшение
        отрицательно. Интерфейс раскрашивает отрицательную дельту как рост;
        обратный знак давал у фразы на первой позиции «↓ 8».
        """
        kw = self._keyword(db, project)
        now = datetime.now(timezone.utc)
        for weeks_ago, pos in ((4, 9), (0, 1)):
            db.add(Ranking(keyword_id=kw.id, engine=Engine.yandex, position=pos,
                           checked_at=now - timedelta(weeks=weeks_ago)))
        db.commit()

        row = rankings_summary(db, project.id)[0]
        assert row["yandex"]["position"] == 1
        assert row["yandex"]["delta"] == -8

    def test_fall_gives_positive_delta(self, db, project):
        kw = self._keyword(db, project)
        now = datetime.now(timezone.utc)
        for weeks_ago, pos in ((4, 3), (0, 12)):
            db.add(Ranking(keyword_id=kw.id, engine=Engine.yandex, position=pos,
                           checked_at=now - timedelta(weeks=weeks_ago)))
        db.commit()

        row = rankings_summary(db, project.id)[0]
        assert row["yandex"]["delta"] == 9

    def test_dashboard_top10_delta_uses_same_sign_convention(self, db, project):
        """Сводный дашборд восстанавливает прошлую позицию из дельты.

        Число запросов в ТОП-10 за период считается по прошлым позициям, и при
        рассогласовании знака дельты они восстанавливались бы зеркально: рост в
        ТОП-10 выглядел бы падением.
        """
        kw = self._keyword(db, project)
        now = datetime.now(timezone.utc)
        for weeks_ago, pos in ((4, 9), (0, 1)):        # фраза вошла в ТОП-3, была в ТОП-10
            for engine in (Engine.yandex, Engine.google):
                db.add(Ranking(keyword_id=kw.id, engine=engine, position=pos,
                               checked_at=now - timedelta(weeks=weeks_ago)))
        db.commit()

        payload = dashboard_payload(db, project)
        assert payload["avg_position"]["value"] == 1.0
        assert payload["avg_position"]["delta"] == -8.0    # средняя позиция улучшилась


class TestWebvitalsSummary:
    def test_latest_value_of_each_metric_is_shown(self, db, project):
        """Карточки аудита показывают последний замер, а не первый по истории.

        Проверяется и cwv_good_share, который выводится под ключом good_share:
        расхождение кода и ключа приводило к тому, что каждая строка
        перезаписывала предыдущую и на экран попадало самое старое значение.
        """
        now = datetime.now(timezone.utc)
        for weeks_ago, lcp, good in ((10, 4.8, 27.0), (1, 3.0, 50.0), (0, 2.4, 59.4)):
            ts = now - timedelta(weeks=weeks_ago)
            add(db, project, "lcp", lcp, ts, meta={"strategy": "mobile"})
            add(db, project, "cwv_good_share", good, ts, meta={"strategy": "mobile"})
        db.commit()

        summary = webvitals_summary(db, project.id, strategy="mobile")
        assert summary["metrics"]["lcp"]["value"] == pytest.approx(2.4)
        assert summary["metrics"]["good_share"]["value"] == pytest.approx(59.4)

    def test_page_rows_go_to_optimization_list(self, db, project):
        now = datetime.now(timezone.utc)
        add(db, project, "lcp", 2.4, now, meta={"strategy": "mobile"})
        add(db, project, "lcp", 3.4, now, url="https://example.ru/catalog/",
            meta={"strategy": "mobile"})
        db.commit()

        summary = webvitals_summary(db, project.id, strategy="mobile")
        assert summary["metrics"]["lcp"]["value"] == pytest.approx(2.4)
        assert [p["url"] for p in summary["pages"]] == ["https://example.ru/catalog/"]


class TestVviCurrent:
    def test_delta_month_compares_with_fourth_week_back(self, db, project):
        now = datetime.now(timezone.utc)
        for weeks_ago, share in ((4, 40.0), (3, 45.0), (2, 50.0), (1, 55.0), (0, 60.0)):
            add(db, project, "top10_share", share, now - timedelta(weeks=weeks_ago))
        db.commit()

        current = vvi_current(db, project)
        assert current["vvi"] == pytest.approx(60.0)      # присутствует только группа SEO
        assert current["delta_month"] == pytest.approx(20.0)

    def test_quality_reports_incomplete_groups(self, db, project):
        """Индекс по одному показателю помечается признаком «неполные данные»."""
        add(db, project, "top10_share", 60.0, datetime.now(timezone.utc))
        db.commit()

        quality = vvi_current(db, project)["quality"]
        assert not quality["reliable"]
        assert set(quality["incomplete_groups"]) == {"seo", "tech", "geo", "aeo"}
        assert quality["completeness"]["seo"] == {
            "expected": 8, "present": 1, "missing_share": 0.875, "incomplete": True}
