"""Модульные тесты нормирования показателей и свёртки индекса VVI.

Эталонные примеры — из численного примера раздела 2.2 ВКР.
"""
import pytest

from app.kpi.catalog import KPI_BY_CODE
from app.kpi.normalize import normalize_value
from app.kpi.vvi import compute_vvi, deviation_signal


class TestNormalize:
    def test_down_metric_lcp_at_best(self):
        # LCP: «меньше — лучше», диапазон 0.5…6.0
        assert normalize_value(KPI_BY_CODE["lcp"], 0.5) == 100.0

    def test_down_metric_lcp_at_worst(self):
        assert normalize_value(KPI_BY_CODE["lcp"], 6.0) == 0.0

    def test_up_metric_top10(self):
        assert normalize_value(KPI_BY_CODE["top10_share"], 50.0) == 50.0

    def test_clipping_outside_range(self):
        # Значения за пределами диапазона усекаются до границ шкалы
        assert normalize_value(KPI_BY_CODE["lcp"], 12.0) == 0.0
        assert normalize_value(KPI_BY_CODE["top10_share"], 150.0) == 100.0

    def test_threshold_metric_reaches_max_at_target(self):
        # Порог «доля Good ≥ 90 %» — максимум шкалы при выполнении порога
        assert normalize_value(KPI_BY_CODE["cwv_good_share"], 90.0) == 100.0
        assert normalize_value(KPI_BY_CODE["cwv_good_share"], 95.0) == 100.0
        assert normalize_value(KPI_BY_CODE["cwv_good_share"], 45.0) == 50.0


class TestVVI:
    def test_numeric_example_from_thesis(self):
        """Численный пример раздела 2.2: группы 80/66/72/59, веса 0.4/0.2/0.2/0.2 → VVI = 71.4."""
        weights = {"seo": 0.4, "tech": 0.2, "geo": 0.2, "aeo": 0.2}
        group_scores = {"seo": 80.0, "tech": 66.0, "geo": 72.0, "aeo": 59.0}
        vvi = sum(weights[g] * group_scores[g] for g in weights)
        assert vvi == pytest.approx(71.4)

    def test_compute_vvi_bounds(self):
        weights = {"seo": 0.4, "tech": 0.2, "geo": 0.2, "aeo": 0.2}
        raw = {"top10_share": 100.0, "lcp": 0.5, "nap_completeness": 100.0,
               "ai_citation_share": 100.0}
        result = compute_vvi(raw, weights)
        assert result.vvi == 100.0

    def test_compute_vvi_monotonic(self):
        """Индекс монотонно возрастает при улучшении любого частного показателя."""
        weights = {"seo": 0.4, "tech": 0.2, "geo": 0.2, "aeo": 0.2}
        raw = {"top10_share": 40.0, "lcp": 3.0, "nap_completeness": 80.0,
               "ai_citation_share": 30.0}
        base = compute_vvi(raw, weights).vvi
        improved = compute_vvi({**raw, "lcp": 2.0}, weights).vvi
        assert improved > base

    def test_missing_metrics_do_not_zero_index(self):
        """Линейная свёртка устойчива к отсутствующим показателям (молодые проекты)."""
        weights = {"seo": 0.4, "tech": 0.2, "geo": 0.2, "aeo": 0.2}
        result = compute_vvi({"top10_share": 60.0}, weights)
        assert result.vvi > 0

    def test_invalid_weights_rejected(self):
        with pytest.raises(ValueError):
            compute_vvi({"top10_share": 50.0}, {"seo": 0.5, "tech": 0.2, "geo": 0.2, "aeo": 0.2})


class TestDeviationSignal:
    def test_below_threshold_triggers(self):
        need, reason = deviation_signal(55.0, None, threshold=60.0, max_drop=2.0)
        assert need and "порогового" in reason

    def test_drop_exceeding_delta_triggers(self):
        """Пример из ВКР: 71.4 → 68.4, ΔVVI = −3.0 при δ = 2 — сигнал подаётся."""
        need, reason = deviation_signal(68.4, 71.4, threshold=60.0, max_drop=2.0)
        assert need and "δ" in reason

    def test_small_noise_ignored(self):
        """Пороговое правило защищает от реагирования на «шум» малых колебаний."""
        need, _ = deviation_signal(70.5, 71.4, threshold=60.0, max_drop=2.0)
        assert not need
