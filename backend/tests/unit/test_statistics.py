"""Pure statistics tests (FR-07/FR-08; DEMO_DEFAULT thresholds per config)."""

from hr_assistant.features.alerts.domain import statistics as stats


def test_rolling_median_mad_basic() -> None:
    center, scale = stats.rolling_median_mad([5, 5, 5, 5, 6, 5, 5], window=5)
    assert center == 5.0
    assert 0 <= scale <= 1.6  # tiny MAD


def test_rolling_median_mad_flat_series_zero_scale() -> None:
    center, scale = stats.rolling_median_mad([1, 1, 1, 1], window=4)
    assert center == 1.0 and scale == 0.0


def test_robust_z_sign_and_scale() -> None:
    assert stats.robust_z(2.0, 5.0, 1.0) == -3.0
    assert stats.robust_z(5.0, 5.0, 1.0) == 0.0
    assert stats.robust_z(2.0, 5.0, 0.0) == 0.0  # degenerate scale


def test_deviated_is_one_sided_down() -> None:
    assert stats.deviated(1.0, 5.0, 1.0)  # z = -4 → deviated
    assert not stats.deviated(9.0, 5.0, 1.0)  # z = +4 → NOT "deviated" (down-side only)


def test_ewma_stability() -> None:
    out = stats.ewma([5, 5, 5, 5], alpha=0.4)
    assert all(abs(x - 5.0) < 1e-9 for x in out)
    out2 = stats.ewma([10, 0, 0, 0], alpha=0.4)
    assert out2[0] == 10 and out2[-1] < out2[0]  # decays


def test_cusum_detects_gradual_down_drift() -> None:
    # stable early plateau, then a gradual decline (P-TALK shape)
    series = [6, 6, 5, 5, 5, 4, 3, 3, 3, 2, 2, 1]
    center, scale = stats.rolling_median_mad(series[:-3], window=len(series))
    drifting, s_max = stats.cusum(series[-3:], center, scale, direction="down")
    assert drifting and s_max >= stats.CUSUM_DRIFT_H


def test_cusum_no_drift_on_stable_series() -> None:
    center, scale = stats.rolling_median_mad([3] * 9, window=9)
    drifting, _ = stats.cusum([3, 3, 3], center, scale, direction="down")
    assert not drifting


def test_cusum_up_direction_for_slip_rates() -> None:
    center, scale = 0.05, 0.05
    drifting, _ = stats.cusum([0.3, 0.45, 0.55], center, scale, direction="up")
    assert drifting


def test_confidence_by_history_length() -> None:
    assert stats.confidence_for(2) == "low"  # AT-F2-03
    assert stats.confidence_for(8) == "medium"
    assert stats.confidence_for(16) == "high"
