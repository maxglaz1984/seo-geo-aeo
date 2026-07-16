"""Аналитические выборки для дашбордов и расчёт индекса VVI по истории метрик."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.kpi.catalog import KPI_BY_CODE
from app.kpi.quality import cross_check_business_metric
from app.kpi.vvi import VVIResult, compute_vvi
from app.models import AIAnswer, Keyword, Metric, Project, Ranking, RecStatus, Recommendation

NOT_FOUND_POSITION = 101  # позиция «не найдено в ТОП-100»


def _week_start(ts: datetime) -> datetime:
    monday = ts - timedelta(days=ts.weekday())
    return monday.replace(hour=0, minute=0, second=0, microsecond=0)


def weekly_raw_values(db: Session, project_id: int, weeks: int = 26) -> dict[datetime, dict[str, float]]:
    """Средненедельные сырые значения KPI: {начало недели: {код: значение}}.

    Учитываются только общесайтовые замеры (url не задан). Постраничные строки
    того же показателя — например, LCP отдельных страниц из аудита Core Web
    Vitals — описывают конкретный URL, а не проект целиком, и в свёртку индекса
    не входят: иначе несколько проблемных страниц смещали бы групповой агрегат.
    """
    since = datetime.now(timezone.utc) - timedelta(weeks=weeks)
    rows = db.execute(
        select(Metric.metric_code, Metric.ts, Metric.value)
        .where(Metric.project_id == project_id, Metric.ts >= since,
               Metric.url == "", Metric.metric_code.in_(list(KPI_BY_CODE)))
    ).all()

    acc: dict[tuple[datetime, str], list[float]] = defaultdict(list)
    for code, ts, value in rows:
        acc[(_week_start(ts), code)].append(value)

    weekly: dict[datetime, dict[str, float]] = defaultdict(dict)
    for (week, code), values in acc.items():
        weekly[week][code] = sum(values) / len(values)
    return dict(sorted(weekly.items()))


def vvi_series(db: Session, project: Project, weeks: int = 26) -> list[dict]:
    """Недельный ряд индекса VVI с органическим трафиком для сводного графика."""
    return [point for point, _ in _vvi_points(db, project, weeks)]


def _vvi_points(db: Session, project: Project, weeks: int = 26) -> list[tuple[dict, VVIResult]]:
    """Недельный ряд вместе с полными результатами свёртки (нужны признаки полноты)."""
    weekly = weekly_raw_values(db, project.id, weeks)
    points = []
    for week, raw in weekly.items():
        result = compute_vvi(raw, project.vvi_weights, project.kpi_ranges)
        points.append(({
            "date": week.date().isoformat(),
            "vvi": result.vvi,
            "groups": result.group_scores,
            "organic_traffic": round(raw.get("organic_traffic", 0.0)),
        }, result))
    return points


def data_quality(result: VVIResult, series: list[dict]) -> dict:
    """Признаки достоверности индекса для интерфейса (раздел 2.2.1)."""
    return {
        "reliable": result.reliable,
        "incomplete_groups": list(result.incomplete_groups),
        "completeness": {
            g: {"expected": c.expected, "present": c.present,
                "missing_share": c.missing_share, "incomplete": c.incomplete}
            for g, c in result.completeness.items()
        },
        "cross_check": cross_check_business_metric(series),
    }


def vvi_current(db: Session, project: Project, weeks: int = 26) -> dict:
    points = _vvi_points(db, project, weeks)
    if not points:
        return {"vvi": None, "delta_month": None, "groups": {}, "series": [],
                "quality": None}
    series = [p for p, _ in points]
    current, result = points[-1]
    month_ago = series[-5] if len(series) >= 5 else series[0]
    return {
        "vvi": current["vvi"],
        "delta_month": round(current["vvi"] - month_ago["vvi"], 1),
        "groups": current["groups"],
        "series": series,
        "quality": data_quality(result, series),
    }


def latest_raw_values(db: Session, project_id: int) -> dict[str, float]:
    """Последнее известное значение каждого KPI (для генерации рекомендаций)."""
    weekly = weekly_raw_values(db, project_id, weeks=8)
    merged: dict[str, float] = {}
    for _, raw in weekly.items():  # поздние недели перекрывают ранние
        merged.update(raw)
    return merged


def rankings_summary(db: Session, project_id: int, period_days: int = 30) -> list[dict]:
    """Таблица позиций: текущая позиция и дельта за период по двум ПС.

    Дельта — изменение значения позиции (pos − prev), поэтому отрицательная
    величина означает рост в выдаче: фраза, поднявшаяся с 9-й строки на 1-ю,
    получает дельту −8. Такое же соглашение действует для средней позиции на
    сводном дашборде, и его же ожидает интерфейс, раскрашивающий уменьшение
    позиции как улучшение.
    """
    now = datetime.now(timezone.utc)
    keywords = db.scalars(select(Keyword).where(Keyword.project_id == project_id)).all()
    if not keywords:
        return []
    kid_list = [k.id for k in keywords]

    rows = db.execute(
        select(Ranking.keyword_id, Ranking.engine, Ranking.position, Ranking.checked_at)
        .where(Ranking.keyword_id.in_(kid_list),
               Ranking.checked_at >= now - timedelta(days=period_days + 7))
        .order_by(Ranking.checked_at)
    ).all()

    # первый и последний замер периода по (фраза, ПС)
    first: dict[tuple, int] = {}
    last: dict[tuple, int] = {}
    for kid, engine, position, _ in rows:
        key = (kid, engine.value)
        first.setdefault(key, position)
        last[key] = position

    items = []
    for kw in keywords:
        entry = {"keyword_id": kw.id, "phrase": kw.phrase, "frequency": kw.frequency,
                 "target_url": kw.target_url}
        for engine in ("yandex", "google"):
            pos = last.get((kw.id, engine))
            prev = first.get((kw.id, engine))
            entry[engine] = {
                "position": pos,
                "delta": (pos - prev) if (pos is not None and prev is not None) else None,
            }
        items.append(entry)
    items.sort(key=lambda x: (x["yandex"]["position"] or NOT_FOUND_POSITION))
    return items


def ranking_series(db: Session, keyword_id: int, date_from: datetime, date_to: datetime) -> list[dict]:
    rows = db.execute(
        select(Ranking.engine, Ranking.position, Ranking.checked_at)
        .where(Ranking.keyword_id == keyword_id,
               Ranking.checked_at >= date_from, Ranking.checked_at <= date_to)
        .order_by(Ranking.checked_at)
    ).all()
    by_date: dict[str, dict] = defaultdict(dict)
    for engine, position, checked_at in rows:
        by_date[checked_at.date().isoformat()][engine.value] = position
    return [{"date": d, "yandex": v.get("yandex"), "google": v.get("google")}
            for d, v in sorted(by_date.items())]


def ai_answers_summary(db: Session, project_id: int, period_days: int = 30) -> dict:
    since = datetime.now(timezone.utc) - timedelta(days=period_days)
    rows = db.execute(
        select(AIAnswer, Keyword.phrase)
        .join(Keyword, AIAnswer.keyword_id == Keyword.id)
        .where(Keyword.project_id == project_id, AIAnswer.checked_at >= since)
        .order_by(AIAnswer.checked_at.desc())
    ).all()

    with_ai = [a for a, _ in rows if a.ai_present]
    cited = [a for a in with_ai if a.domain_cited]
    positions = [a.cite_position for a in cited if a.cite_position]

    by_engine: dict[str, dict] = defaultdict(lambda: {"ai": 0, "cited": 0})
    for a in with_ai:
        by_engine[a.ai_engine.value]["ai"] += 1
        if a.domain_cited:
            by_engine[a.ai_engine.value]["cited"] += 1

    by_type: dict[str, int] = defaultdict(int)
    for a in cited:
        if a.cite_type:
            by_type[a.cite_type.value] += 1

    return {
        "queries_with_ai": len(with_ai),
        "domain_cited": len(cited),
        "citation_share": round(100.0 * len(cited) / len(with_ai), 1) if with_ai else 0.0,
        "avg_cite_position": round(sum(positions) / len(positions), 1) if positions else None,
        "by_engine": [
            {"engine": eng, "citation_share": round(100.0 * v["cited"] / v["ai"], 1) if v["ai"] else 0.0}
            for eng, v in by_engine.items()
        ],
        "by_type": [{"type": t, "count": n} for t, n in by_type.items()],
        "items": [
            {"phrase": phrase, "engine": a.ai_engine.value, "ai_present": a.ai_present,
             "domain_cited": a.domain_cited, "cite_position": a.cite_position,
             "cite_type": a.cite_type.value if a.cite_type else None,
             "checked_at": a.checked_at.isoformat()}
            for a, phrase in rows[:200]
        ],
    }


CWV_META = {
    "lcp": ("с", 2.5), "inp": ("мс", 200.0), "cls": ("", 0.1),
    "fcp": ("с", 1.8), "ttfb": ("мс", 800.0), "cwv_good_share": ("%", 90.0),
}


def _cwv_status(code: str, value: float) -> str:
    unit, threshold = CWV_META[code]
    if code == "cwv_good_share":
        return "good" if value >= threshold else ("needs_improvement" if value >= 60 else "poor")
    if value <= threshold:
        return "good"
    return "needs_improvement" if value <= threshold * 1.6 else "poor"


def webvitals_summary(db: Session, project_id: int, strategy: str = "mobile") -> dict:
    """Последние значения Core Web Vitals для выбранной стратегии (desktop/mobile)."""
    rows = db.execute(
        select(Metric)
        .where(Metric.project_id == project_id,
               Metric.metric_code.in_(list(CWV_META)))
        .order_by(Metric.ts.desc())
        .limit(500)
    ).scalars().all()

    metrics: dict[str, dict] = {}
    pages: list[dict] = []
    for m in rows:
        if (m.meta or {}).get("strategy", "mobile") != strategy:
            continue
        if m.url:  # постраничные значения → список проблемных страниц
            status = _cwv_status(m.metric_code, m.value)
            if status != "good":
                pages.append({"url": m.url, "metric": m.metric_code.upper(),
                              "value": m.value, "status": status})
            continue
        # Строки идут от новых к старым, поэтому берётся первое вхождение кода.
        # Проверять принадлежность нужно по ключу, под которым значение и
        # сохраняется: иначе для cwv_good_share (ключ good_share) условие всегда
        # истинно, каждая строка перезаписывает предыдущую и на экран попадает
        # самое старое значение вместо последнего.
        code_key = "good_share" if m.metric_code == "cwv_good_share" else m.metric_code
        if code_key not in metrics:
            unit, threshold = CWV_META[m.metric_code]
            metrics[code_key] = {
                "value": round(m.value, 3), "threshold": threshold,
                "status": _cwv_status(m.metric_code, m.value),
            }

    good = metrics.get("good_share", {}).get("value", 0.0)
    distribution = {
        "good": round(good, 1),
        "needs_improvement": round(min(100 - good, (100 - good) * 0.6), 1),
        "poor": round(max(0.0, (100 - good) * 0.4), 1),
    }
    return {"metrics": metrics, "distribution": distribution, "pages": pages[:50]}


def dashboard_payload(db: Session, project: Project) -> dict:
    """Данные сводного дашборда (рисунок 8 ВКР)."""
    vvi = vvi_current(db, project)
    summary = rankings_summary(db, project.id, period_days=30)

    found = [i for i in summary if i["yandex"]["position"] or i["google"]["position"]]
    top10_now = sum(1 for i in found
                    if min(i["yandex"]["position"] or NOT_FOUND_POSITION,
                           i["google"]["position"] or NOT_FOUND_POSITION) <= 10)
    positions = [p for i in found for p in (i["yandex"]["position"], i["google"]["position"])
                 if p and p < NOT_FOUND_POSITION]
    avg_pos = round(sum(positions) / len(positions), 1) if positions else None

    # Дельты за период: предыдущая позиция = текущая − delta (delta = pos − prev)
    def _prev(item, engine):
        pos, d = item[engine]["position"], item[engine]["delta"]
        return (pos - d) if (pos is not None and d is not None) else pos

    top10_prev = sum(1 for i in found
                     if min(_prev(i, "yandex") or NOT_FOUND_POSITION,
                            _prev(i, "google") or NOT_FOUND_POSITION) <= 10)
    prev_positions = [p for i in found for p in (_prev(i, "yandex"), _prev(i, "google"))
                      if p and p < NOT_FOUND_POSITION]
    avg_prev = round(sum(prev_positions) / len(prev_positions), 1) if prev_positions else None

    ai = ai_answers_summary(db, project.id, period_days=30)

    # Опережающий сигнал: прогноз индекса, сохранённый аналитическим циклом
    forecast_row = db.scalar(
        select(Metric).where(Metric.project_id == project.id,
                             Metric.metric_code == "vvi_forecast_4w")
        .order_by(Metric.ts.desc())
    )

    # дата первой внедрённой рекомендации — отметка «внедрение» на графике
    first_done = db.scalar(
        select(func.min(Recommendation.created_at))
        .where(Recommendation.project_id == project.id, Recommendation.status == RecStatus.done)
    )
    return {
        "vvi": {
            "current": {"vvi": vvi["vvi"], "delta_month": vvi["delta_month"],
                        "groups": vvi["groups"]},
            "quality": vvi["quality"],
            "series": vvi["series"],
            "forecast_4w": round(forecast_row.value, 1) if forecast_row else None,
            "implementation_date": first_done.date().isoformat() if first_done else None,
        },
        "top10_count": {"value": top10_now, "delta": top10_now - top10_prev},
        "avg_position": {"value": avg_pos,
                         "delta": round(avg_pos - avg_prev, 1)
                         if (avg_pos is not None and avg_prev is not None) else None},
        "ai_presence": {"value": ai["citation_share"], "delta": None},
    }
