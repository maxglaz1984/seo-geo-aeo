"""Интегральный индекс видимости VVI (Visibility Value Index) — раздел 2.2 ВКР.

Свёртка построена в два уровня, что отделяет настройку приоритетов бизнеса от
состава показателей. На нижнем уровне нормированные показатели группы g
сворачиваются в групповой агрегат внутригрупповыми весами vg,i:

    Ĝg = Σᵢ∈g vg,i · k̂ᵢ,   Σᵢ∈g vg,i = 1

На верхнем уровне групповые агрегаты сворачиваются в индекс весами групп Wg:

    VVI = Σg Wg · Ĝg,   Σg Wg = 1,   Wg ≥ 0

Прототип реализует базовую стадию развития модели (раздел 2.2): веса групп Wg
задаются экспертно по типу проекта, веса показателей внутри групп — равномерные.
Прежняя запись VVI = Σ wᵢ·k̂ᵢ — частный случай при wᵢ = Wg·vg,i.

Пороговое правило управления по отклонению:
сигнал подаётся, если VVIₜ < V* либо ΔVVIₜ = VVIₜ − VVIₜ₋₁ < −δ.

Корректность расчёта контролируется инвариантами и признаком полноты данных
(раздел 2.2.1, реализация — app/kpi/quality.py).
"""
from dataclasses import dataclass

from app.kpi.catalog import GROUPS, KPI_BY_CODE, KPI_BY_GROUP
from app.kpi.normalize import Ranges, normalize_value
from app.kpi.quality import (
    GroupCompleteness,
    check_index,
    check_normalized,
    check_weights,
    completeness,
)


@dataclass
class VVIResult:
    vvi: float
    group_scores: dict[str, float | None]   # агрегат Ĝg каждой группы 0–100 (None — нет данных)
    normalized: dict[str, float]            # нормированные значения показателей k̂ᵢ
    contributions: dict[str, float]         # вклад Wg·Ĝg каждой группы в итоговый балл
    completeness: dict[str, GroupCompleteness]  # полнота данных по группам
    incomplete_groups: tuple[str, ...]      # группы, помеченные признаком «неполные данные»

    @property
    def reliable(self) -> bool:
        """Признак достоверности: данных достаточно для формирования сигналов."""
        return not self.incomplete_groups


def compute_group_scores(
    raw_values: dict[str, float], ranges: Ranges = None
) -> tuple[dict[str, float | None], dict[str, float]]:
    """Нормирует сырые значения и сворачивает их в групповые агрегаты Ĝg.

    raw_values: {код KPI: сырое значение}. Показатели без данных пропускаются —
    линейная свёртка устойчива к отсутствующим слагаемым (обоснование в 2.2),
    агрегат рассчитывается по неполному составу с перенормировкой весов vg,i
    на присутствующие показатели. Группа без единого показателя получает агрегат
    None и исключается из свёртки: приписывать ей нулевой балл значило бы
    занижать индекс за отсутствие данных, а не за состояние сайта.
    """
    normalized: dict[str, float] = {}
    sums: dict[str, float] = {g: 0.0 for g in GROUPS}
    weights: dict[str, float] = {g: 0.0 for g in GROUPS}

    for code, value in raw_values.items():
        kpi = KPI_BY_CODE.get(code)
        if kpi is None:      # сопутствующие и служебные метрики в свёртку не входят
            continue
        score = normalize_value(kpi, value, ranges)
        normalized[code] = score
        sums[kpi.group] += score * kpi.weight
        weights[kpi.group] += kpi.weight

    check_normalized(normalized)

    group_scores: dict[str, float | None] = {
        g: (sums[g] / weights[g]) if weights[g] > 0 else None for g in GROUPS
    }
    return group_scores, normalized


def compute_vvi(raw_values: dict[str, float], group_weights: dict[str, float],
                ranges: Ranges = None) -> VVIResult:
    """Вычисляет интегральный индекс VVI по сырым значениям показателей.

    Нарушение любого инварианта расчётного ядра поднимает InvariantViolation:
    расчёт по проекту останавливается, а вызывающая сторона фиксирует инцидент
    в журнале (раздел 2.2.1).
    """
    check_weights(group_weights)

    group_scores, normalized = compute_group_scores(raw_values, ranges)
    present = [g for g in GROUPS if group_scores[g] is not None]

    # Веса перенормируются на группы с данными: иначе отсутствие целой группы
    # уменьшало бы индекс пропорционально её весу
    total_weight = sum(group_weights.get(g, 0.0) for g in present)
    contributions: dict[str, float] = {}
    for g in present:
        share = group_weights.get(g, 0.0) / total_weight if total_weight > 0 else 0.0
        contributions[g] = share * group_scores[g]
    vvi = round(sum(contributions.values()), 1)
    check_index(vvi)

    stats = completeness(normalized)
    incomplete = tuple(g for g in GROUPS if stats[g].incomplete)

    return VVIResult(
        vvi=vvi,
        group_scores={g: (round(s, 1) if s is not None else None)
                      for g, s in group_scores.items()},
        normalized=normalized,
        contributions={g: round(c, 2) for g, c in contributions.items()},
        completeness=stats,
        incomplete_groups=incomplete,
    )


def deviation_signal(vvi_current: float, vvi_previous: float | None,
                     threshold: float, max_drop: float,
                     reliable: bool = True) -> tuple[bool, str]:
    """Пороговое правило управления по отклонению.

    Возвращает (нужны_ли_рекомендации, причина). Индекс, помеченный признаком
    «неполные данные», исключается из формирования сигналов (раздел 2.2.1):
    отклонение, вызванное отсутствием данных, не должно порождать рекомендации.
    """
    if not reliable:
        return False, ""
    if vvi_current < threshold:
        return True, f"Индекс VVI ({vvi_current:.1f}) ниже порогового значения V* = {threshold:.1f}"
    if vvi_previous is not None:
        delta = vvi_current - vvi_previous
        if delta < -max_drop:
            return True, (
                f"Снижение индекса ΔVVI = {delta:.1f} превышает допустимое δ = {max_drop:.1f}"
            )
    return False, ""


def group_inner_weights(group: str) -> dict[str, float]:
    """Внутригрупповые веса vg,i показателей группы (для отображения настроек)."""
    members = KPI_BY_GROUP[group]
    total = sum(k.weight for k in members)
    return {k.code: round(k.weight / total, 4) for k in members}
