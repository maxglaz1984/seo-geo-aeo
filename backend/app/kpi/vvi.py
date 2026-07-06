"""Интегральный индекс видимости VVI (Visibility Value Index) — раздел 2.2 ВКР.

VVI = Σ wᵢ · k̂ᵢ,  Σ wᵢ = 1,  wᵢ ≥ 0 — взвешенная линейная свёртка
нормированных показателей. Свёртка выполняется в два уровня:
внутри группы показатели усредняются с внутригрупповыми весами,
затем групповые агрегаты сворачиваются с экспертными весами групп.

Пороговое правило управления по отклонению:
сигнал подаётся, если VVIₜ < V* либо ΔVVIₜ = VVIₜ − VVIₜ₋₁ < −δ.
"""
from dataclasses import dataclass

from app.kpi.catalog import GROUPS, KPI_BY_CODE
from app.kpi.normalize import normalize_value


@dataclass
class VVIResult:
    vvi: float
    group_scores: dict[str, float]          # агрегат каждой группы 0–100
    normalized: dict[str, float]            # нормированные значения показателей
    contributions: dict[str, float]         # вклад каждой группы в итоговый балл


def compute_group_scores(raw_values: dict[str, float]) -> tuple[dict[str, float], dict[str, float]]:
    """Нормирует сырые значения и агрегирует их по группам.

    raw_values: {код KPI: сырое значение}. Показатели без данных пропускаются —
    линейная свёртка устойчива к отсутствующим слагаемым (обоснование в 2.2).
    """
    normalized: dict[str, float] = {}
    sums: dict[str, float] = {g: 0.0 for g in GROUPS}
    weights: dict[str, float] = {g: 0.0 for g in GROUPS}

    for code, value in raw_values.items():
        kpi = KPI_BY_CODE.get(code)
        if kpi is None:
            continue
        score = normalize_value(kpi, value)
        normalized[code] = score
        sums[kpi.group] += score * kpi.weight
        weights[kpi.group] += kpi.weight

    group_scores = {
        g: (sums[g] / weights[g]) if weights[g] > 0 else 0.0 for g in GROUPS
    }
    return group_scores, normalized


def compute_vvi(raw_values: dict[str, float], group_weights: dict[str, float]) -> VVIResult:
    """Вычисляет интегральный индекс VVI по сырым значениям показателей."""
    total_w = sum(group_weights.get(g, 0.0) for g in GROUPS)
    if abs(total_w - 1.0) > 1e-6:
        raise ValueError(f"Сумма весов групп должна равняться 1, получено {total_w}")

    group_scores, normalized = compute_group_scores(raw_values)
    contributions = {g: group_weights.get(g, 0.0) * group_scores[g] for g in GROUPS}
    vvi = sum(contributions.values())
    return VVIResult(vvi=round(vvi, 1), group_scores={g: round(s, 1) for g, s in group_scores.items()},
                     normalized=normalized, contributions=contributions)


def deviation_signal(vvi_current: float, vvi_previous: float | None,
                     threshold: float, max_drop: float) -> tuple[bool, str]:
    """Пороговое правило управления по отклонению.

    Возвращает (нужны_ли_рекомендации, причина).
    """
    if vvi_current < threshold:
        return True, f"Индекс VVI ({vvi_current:.1f}) ниже порогового значения V* = {threshold:.1f}"
    if vvi_previous is not None:
        delta = vvi_current - vvi_previous
        if delta < -max_drop:
            return True, (
                f"Снижение индекса ΔVVI = {delta:.1f} превышает допустимое δ = {max_drop:.1f}"
            )
    return False, ""
