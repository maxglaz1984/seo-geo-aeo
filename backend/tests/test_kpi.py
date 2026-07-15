"""Модульные тесты нормирования показателей и двухуровневой свёртки индекса VVI.

Эталонные примеры — из численного примера раздела 2.2 ВКР; проверки инвариантов
и полноты данных соответствуют разделу 2.2.1.
"""
import pytest

from app.kpi.catalog import GROUPS, KPI_BY_CODE, KPI_BY_GROUP, KPI_CATALOG
from app.kpi.normalize import denormalize_value, normalize_value
from app.kpi.quality import InvariantViolation, completeness, cross_check_business_metric
from app.kpi.vvi import compute_vvi, deviation_signal


def raw_for_group_scores(scores: dict[str, float]) -> dict[str, float]:
    """Сырые значения, дающие заданные агрегаты Ĝg: все показатели группы = агрегату."""
    return {kpi.code: denormalize_value(kpi, scores[kpi.group]) for kpi in KPI_CATALOG}


class TestCatalog:
    def test_composition_matches_appendix_table(self):
        """Состав каталога — 23 показателя группами 8/5/5/5 (приложение 7, таблица П.7)."""
        assert len(KPI_CATALOG) == 23
        assert [len(KPI_BY_GROUP[g]) for g in GROUPS] == [8, 5, 5, 5]

    def test_numbering_is_continuous_and_grouped(self):
        assert [k.number for k in KPI_CATALOG] == list(range(1, 24))

    def test_ai_screen_metrics_are_numbers_19_to_21(self):
        """Раздел 3.2 связывает экранную форму ИИ-ответов с показателями 19–21."""
        assert [KPI_BY_CODE[c].number for c in
                ("ai_block_share", "ai_citation_share", "ai_cite_position")] == [19, 20, 21]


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

    def test_project_ranges_override_catalog_defaults(self):
        """Границы могут задаваться статистикой проекта за период (раздел 2.2)."""
        kpi = KPI_BY_CODE["organic_traffic"]
        assert normalize_value(kpi, 9000.0) == pytest.approx(9.0)          # умолчание 0…100000
        assert normalize_value(kpi, 9000.0, {"organic_traffic": (0, 12000)}) == pytest.approx(75.0)

    def test_denormalize_is_inverse_of_normalize(self):
        for code in ("avg_position", "top10_share", "lcp", "cwv_good_share", "reviews_rating"):
            kpi = KPI_BY_CODE[code]
            for score in (0.0, 12.5, 55.5, 99.0):
                assert normalize_value(kpi, denormalize_value(kpi, score)) == pytest.approx(score)

    def test_degenerate_range_violates_invariant(self):
        """Инвариант kᵢ,max > kᵢ,min: при равных границах расчёт останавливается."""
        with pytest.raises(InvariantViolation, match="kᵢ,max > kᵢ,min"):
            normalize_value(KPI_BY_CODE["top10_share"], 50.0, {"top10_share": (40, 40)})


class TestVVI:
    def test_numeric_example_from_thesis(self):
        """Численный пример раздела 2.2: группы 80/66/72/59, веса 0.4/0.2/0.2/0.2 → VVI = 71.4."""
        weights = {"seo": 0.4, "tech": 0.2, "geo": 0.2, "aeo": 0.2}
        raw = raw_for_group_scores({"seo": 80.0, "tech": 66.0, "geo": 72.0, "aeo": 59.0})
        result = compute_vvi(raw, weights)
        assert result.group_scores == {"seo": 80.0, "tech": 66.0, "geo": 72.0, "aeo": 59.0}
        assert result.vvi == pytest.approx(71.4)

    def test_group_contributions_are_additive(self):
        """Вклад каждой группы Wg·Ĝg виден в явном виде (раздел 2.2.1)."""
        weights = {"seo": 0.4, "tech": 0.2, "geo": 0.2, "aeo": 0.2}
        result = compute_vvi(raw_for_group_scores(
            {"seo": 80.0, "tech": 66.0, "geo": 72.0, "aeo": 59.0}), weights)
        assert result.contributions == {"seo": 32.0, "tech": 13.2, "geo": 14.4, "aeo": 11.8}
        assert sum(result.contributions.values()) == pytest.approx(result.vvi)

    def test_aeo_drop_reproduces_thesis_scenario(self):
        """Раздел 2.2: агрегат AEO 59 → 44 при неизменных группах даёт VVI 68.4."""
        weights = {"seo": 0.4, "tech": 0.2, "geo": 0.2, "aeo": 0.2}
        result = compute_vvi(raw_for_group_scores(
            {"seo": 80.0, "tech": 66.0, "geo": 72.0, "aeo": 44.0}), weights)
        assert result.vvi == pytest.approx(68.4)

    def test_error_of_single_kpi_is_bounded_by_its_weight(self):
        """Ограниченность влияния ошибки: ∂VVI/∂k̂ᵢ = Wg·vg,i (раздел 2.2.1)."""
        weights = {"seo": 0.4, "tech": 0.2, "geo": 0.2, "aeo": 0.2}
        base_raw = raw_for_group_scores({"seo": 80.0, "tech": 66.0, "geo": 72.0, "aeo": 59.0})
        base = compute_vvi(base_raw, weights).vvi
        # полное искажение одного из пяти показателей группы AEO (Wg = 0.2, vg,i = 1/5)
        broken = dict(base_raw, ai_citation_share=0.0)
        delta = abs(compute_vvi(broken, weights).vvi - base)
        assert delta <= 0.2 * (1 / 5) * 100 + 1e-6      # не более 4 баллов из ста

    def test_compute_vvi_bounds(self):
        weights = {"seo": 0.4, "tech": 0.2, "geo": 0.2, "aeo": 0.2}
        result = compute_vvi(raw_for_group_scores(
            {"seo": 100.0, "tech": 100.0, "geo": 100.0, "aeo": 100.0}), weights)
        assert result.vvi == 100.0

    def test_compute_vvi_monotonic(self):
        """Индекс монотонно возрастает при улучшении любого частного показателя."""
        weights = {"seo": 0.4, "tech": 0.2, "geo": 0.2, "aeo": 0.2}
        raw = raw_for_group_scores({"seo": 40.0, "tech": 40.0, "geo": 40.0, "aeo": 40.0})
        base = compute_vvi(raw, weights).vvi
        improved = compute_vvi(dict(raw, lcp=2.0), weights).vvi
        assert improved > base

    def test_missing_metrics_do_not_zero_index(self):
        """Линейная свёртка устойчива к отсутствующим показателям (молодые проекты)."""
        weights = {"seo": 0.4, "tech": 0.2, "geo": 0.2, "aeo": 0.2}
        result = compute_vvi({"top10_share": 60.0}, weights)
        assert result.vvi > 0

    def test_absent_group_is_excluded_not_scored_zero(self):
        """Группа без данных исключается из свёртки, а не получает нулевой балл."""
        weights = {"seo": 0.4, "tech": 0.2, "geo": 0.2, "aeo": 0.2}
        raw = {kpi.code: denormalize_value(kpi, 80.0)
               for kpi in KPI_CATALOG if kpi.group != "aeo"}
        result = compute_vvi(raw, weights)
        assert result.group_scores["aeo"] is None
        assert result.vvi == pytest.approx(80.0)

    def test_invalid_weights_rejected(self):
        with pytest.raises(InvariantViolation, match="Σ Wg = 1"):
            compute_vvi({"top10_share": 50.0}, {"seo": 0.5, "tech": 0.2, "geo": 0.2, "aeo": 0.2})

    def test_negative_weight_rejected(self):
        with pytest.raises(InvariantViolation, match="Wg ≥ 0"):
            compute_vvi({"top10_share": 50.0},
                        {"seo": 1.1, "tech": -0.1, "geo": 0.0, "aeo": 0.0})


class TestCompleteness:
    def test_full_data_is_reliable(self):
        weights = {"seo": 0.4, "tech": 0.2, "geo": 0.2, "aeo": 0.2}
        result = compute_vvi(raw_for_group_scores(
            {"seo": 80.0, "tech": 66.0, "geo": 72.0, "aeo": 59.0}), weights)
        assert result.reliable
        assert result.incomplete_groups == ()

    def test_missing_share_is_computed_explicitly(self):
        """Доля отсутствующих показателей в группе рассчитывается явно (раздел 2.2.1)."""
        stats = completeness({"lcp": 60.0, "inp": 70.0})   # 2 из 5 показателей группы tech
        assert stats["tech"].expected == 5
        assert stats["tech"].present == 2
        assert stats["tech"].missing_share == pytest.approx(0.6)
        assert stats["tech"].incomplete

    def test_incomplete_group_flags_index(self):
        weights = {"seo": 0.4, "tech": 0.2, "geo": 0.2, "aeo": 0.2}
        raw = raw_for_group_scores({"seo": 80.0, "tech": 66.0, "geo": 72.0, "aeo": 59.0})
        for code in ("lcp", "inp", "cls"):    # в группе tech остаётся 2 показателя из 5
            del raw[code]
        result = compute_vvi(raw, weights)
        assert not result.reliable
        assert result.incomplete_groups == ("tech",)

    def test_incomplete_index_produces_no_signal(self):
        """Индекс с признаком «неполные данные» исключается из формирования сигналов."""
        need, reason = deviation_signal(40.0, 71.4, threshold=60.0, max_drop=2.0, reliable=False)
        assert not need and reason == ""


class TestCrossCheck:
    def _series(self, vvi_values, traffic_values):
        return [{"vvi": v, "organic_traffic": t} for v, t in zip(vvi_values, traffic_values)]

    def test_diverging_dynamics_reported(self):
        """Рост индекса при падении трафика — индикатор возможной ошибки расчёта."""
        message = cross_check_business_metric(
            self._series([60, 62, 64, 66, 70], [9000, 8000, 7000, 6000, 5000]))
        assert message and "расходится" in message

    def test_consistent_dynamics_pass_silently(self):
        assert cross_check_business_metric(
            self._series([60, 62, 64, 66, 70], [5000, 6000, 7000, 8000, 9000])) is None

    def test_small_changes_are_not_flagged(self):
        assert cross_check_business_metric(
            self._series([70.0, 70.2, 70.4, 70.6, 71.0], [9000, 8990, 8980, 8970, 8960])) is None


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
