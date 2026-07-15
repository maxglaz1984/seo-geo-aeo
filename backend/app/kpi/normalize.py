"""Нормирование разнородных показателей к безразмерной шкале 0–100 (раздел 2.2 ВКР).

Для показателей «больше — лучше»:
    k̂ = 100 · (k − k_min) / (k_max − k_min)
для показателей «меньше — лучше»:
    k̂ = 100 · (k_max − k) / (k_max − k_min)
для пороговых — кусочно-линейная функция, достигающая максимума при выполнении порога.
Значения за пределами диапазона усекаются до границ шкалы.

Границы kᵢ,min и kᵢ,max задаются либо нормативным порогом, либо статистикой
проекта за предшествующий период (раздел 2.2). Второй случай поддержан
параметром ranges: проектные границы перекрывают умолчания каталога — без этого
масштабозависимые показатели (трафик, число страниц, ссылочная масса) занижали бы
оценку небольших проектов, у которых значения лежат в начале общего диапазона.
"""
from app.kpi.catalog import KpiDef
from app.kpi.quality import InvariantViolation

Ranges = dict[str, tuple[float, float]] | dict[str, list] | None


def effective_range(kpi: KpiDef, ranges: Ranges = None) -> tuple[float, float]:
    """Границы нормирования показателя с учётом проектного переопределения.

    Инвариант kᵢ,max > kᵢ,min проверяется здесь: при kᵢ,min = kᵢ,max нормирование
    вырождается в деление на ноль, поэтому расчёт останавливается контролируемой
    ошибкой, а не даёт молчаливо искажённое значение (раздел 2.2.1).
    """
    lo, hi = kpi.lo, kpi.hi
    override = (ranges or {}).get(kpi.code)
    if override is not None:
        lo, hi = float(override[0]), float(override[1])
    if hi <= lo:
        raise InvariantViolation(
            f"Нарушен инвариант kᵢ,max > kᵢ,min для показателя «{kpi.code}»: "
            f"kᵢ,min = {lo:g}, kᵢ,max = {hi:g}"
        )
    return lo, hi


def normalize_value(kpi: KpiDef, value: float, ranges: Ranges = None) -> float:
    """Возвращает нормированное значение показателя на шкале 0–100."""
    lo, hi = effective_range(kpi, ranges)

    if kpi.direction == "up":
        score = 100.0 * (value - lo) / (hi - lo)
    elif kpi.direction == "down":
        score = 100.0 * (hi - value) / (hi - lo)
    elif kpi.direction == "threshold":
        # Порог достигнут — максимум шкалы; ниже порога — линейный рост от lo к порогу
        target = kpi.target if kpi.target is not None else hi
        if value >= target:
            score = 100.0
        else:
            score = 100.0 * (value - lo) / (target - lo) if target > lo else 0.0
    else:
        raise ValueError(f"Неизвестное направление оптимизации: {kpi.direction}")

    return max(0.0, min(100.0, score))


def denormalize_value(kpi: KpiDef, score: float, ranges: Ranges = None) -> float:
    """Обратное преобразование: нормированная оценка → значение в единицах показателя.

    Используется при подготовке демонстрационных данных и при пересчёте целевых
    ориентиров рекомендаций из желаемого вклада в индекс.
    """
    lo, hi = effective_range(kpi, ranges)
    share = max(0.0, min(100.0, score)) / 100.0

    if kpi.direction == "up":
        return lo + share * (hi - lo)
    if kpi.direction == "down":
        return hi - share * (hi - lo)
    if kpi.direction == "threshold":
        target = kpi.target if kpi.target is not None else hi
        return target if share >= 1.0 else lo + share * (target - lo)
    raise ValueError(f"Неизвестное направление оптимизации: {kpi.direction}")
