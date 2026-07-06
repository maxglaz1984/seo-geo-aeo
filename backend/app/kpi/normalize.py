"""Нормирование разнородных показателей к безразмерной шкале 0–100 (раздел 2.2 ВКР).

Для показателей «больше — лучше»:
    k̂ = 100 · (k − k_min) / (k_max − k_min)
для показателей «меньше — лучше»:
    k̂ = 100 · (k_max − k) / (k_max − k_min)
для пороговых — кусочно-линейная функция, достигающая максимума при выполнении порога.
Значения за пределами диапазона усекаются до границ шкалы.
"""
from app.kpi.catalog import KpiDef


def normalize_value(kpi: KpiDef, value: float) -> float:
    """Возвращает нормированное значение показателя на шкале 0–100."""
    lo, hi = kpi.lo, kpi.hi
    if hi <= lo:
        raise ValueError(f"Некорректный диапазон нормирования для {kpi.code}")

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
