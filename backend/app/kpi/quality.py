"""Контроль корректности расчёта индекса видимости (раздел 2.2.1 ВКР).

Раздел систематизирует источники ошибок расчёта и задаёт для каждого класса
механизм контроля. Здесь реализованы те из них, что относятся к расчётному ядру:

* инвариантные проверки — 0 ≤ VVI ≤ 100, 0 ≤ k̂ᵢ ≤ 100, Σ Wg = 1, kᵢ,max > kᵢ,min;
  нарушение любого инварианта останавливает расчёт по проекту и порождает запись
  в журнале, а не молчаливо искажённое число;
* контроль полноты — доля отсутствующих показателей в группе рассчитывается явно;
  при превышении порога агрегат и индекс помечаются признаком «неполные данные»
  и исключаются из формирования сигналов;
* кросс-проверка с бизнес-метрикой — расхождение динамики индекса и независимого
  показателя (органического трафика) трактуется как индикатор возможной ошибки
  и выносится в ленту уведомлений.

Валидация входных данных pydantic-схемами выполняется на границе системы
(app/connectors), дедупликация — движком ReplacingMergeTree (app/clickhouse.py).
"""
from dataclasses import dataclass

from app.kpi.catalog import GROUPS, KPI_BY_GROUP

# Доля отсутствующих показателей группы, выше которой агрегат признаётся
# рассчитанным по неполному составу и не допускается к формированию сигналов.
MAX_MISSING_SHARE = 0.5

# Минимальное расхождение направлений динамики индекса и бизнес-метрики,
# при котором расхождение выносится в ленту уведомлений (в баллах и процентах).
CROSS_CHECK_VVI_DELTA = 2.0
CROSS_CHECK_TRAFFIC_DELTA = 10.0


class InvariantViolation(ValueError):
    """Нарушение инварианта расчётного ядра — расчёт по проекту останавливается."""


@dataclass(frozen=True)
class GroupCompleteness:
    """Полнота данных группы показателей."""

    group: str
    expected: int          # число показателей группы по каталогу
    present: int           # из них фактически рассчитано
    missing_share: float   # доля отсутствующих, 0…1

    @property
    def incomplete(self) -> bool:
        return self.missing_share > MAX_MISSING_SHARE


def check_weights(group_weights: dict[str, float]) -> None:
    """Инвариант конфигурации весов: Σ Wg = 1 при Wg ≥ 0."""
    negative = [g for g in GROUPS if group_weights.get(g, 0.0) < 0]
    if negative:
        raise InvariantViolation(
            f"Нарушен инвариант Wg ≥ 0: отрицательные веса групп {', '.join(negative)}"
        )
    total = sum(group_weights.get(g, 0.0) for g in GROUPS)
    if abs(total - 1.0) > 1e-6:
        raise InvariantViolation(
            f"Нарушен инвариант нормировки Σ Wg = 1: сумма весов групп равна {total:g}"
        )


def check_normalized(normalized: dict[str, float]) -> None:
    """Инвариант шкалы нормирования: 0 ≤ k̂ᵢ ≤ 100."""
    for code, score in normalized.items():
        if not (0.0 <= score <= 100.0):
            raise InvariantViolation(
                f"Нарушен инвариант 0 ≤ k̂ᵢ ≤ 100: показатель «{code}» = {score:g}"
            )


def check_index(vvi: float) -> None:
    """Инвариант шкалы индекса: 0 ≤ VVI ≤ 100."""
    if not (0.0 <= vvi <= 100.0):
        raise InvariantViolation(f"Нарушен инвариант 0 ≤ VVI ≤ 100: VVI = {vvi:g}")


def completeness(normalized: dict[str, float]) -> dict[str, GroupCompleteness]:
    """Явный расчёт доли отсутствующих показателей по каждой группе."""
    result: dict[str, GroupCompleteness] = {}
    for group in GROUPS:
        expected = len(KPI_BY_GROUP[group])
        present = sum(1 for kpi in KPI_BY_GROUP[group] if kpi.code in normalized)
        missing = (expected - present) / expected if expected else 0.0
        result[group] = GroupCompleteness(group=group, expected=expected,
                                          present=present, missing_share=round(missing, 3))
    return result


def cross_check_business_metric(series: list[dict]) -> str | None:
    """Кросс-проверка динамики индекса с независимой бизнес-метрикой.

    Ожидается ряд элементов {"vvi": …, "organic_traffic": …}. Расхождение
    направлений (индекс заметно растёт при заметном падении органического
    трафика или наоборот) указывает на возможную ошибку расчёта и возвращается
    текстом для ленты уведомлений; при согласованной динамике возвращается None.
    """
    points = [p for p in series if p.get("organic_traffic")]
    if len(points) < 5:
        return None

    current, month_ago = points[-1], points[-5]
    vvi_delta = current["vvi"] - month_ago["vvi"]
    traffic_prev = month_ago["organic_traffic"]
    if not traffic_prev:
        return None
    traffic_delta = 100.0 * (current["organic_traffic"] - traffic_prev) / traffic_prev

    if abs(vvi_delta) < CROSS_CHECK_VVI_DELTA or abs(traffic_delta) < CROSS_CHECK_TRAFFIC_DELTA:
        return None
    if (vvi_delta > 0) == (traffic_delta > 0):
        return None

    return (
        f"Кросс-проверка: динамика индекса VVI ({vvi_delta:+.1f} балла за месяц) "
        f"расходится с динамикой органического трафика ({traffic_delta:+.1f} %). "
        "Возможна ошибка расчёта показателей — значение требует проверки."
    )
