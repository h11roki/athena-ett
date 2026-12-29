import numpy as np
import pandas as pd
import pytest

from ett_forecast.baselines import PersistenceWithHourlyMargin, PersistenceWithMargin
from ett_forecast.calibration import CALIBRATION_DAYS, CoverageCalibrated
from ett_forecast.dataset import HORIZONS, TARGET_COLUMN
from ett_forecast.evaluation import (
    Forecaster,
    margin_at_coverage,
    upper_bound_summary,
    weekly_bootstrap_interval,
    weekly_bootstrap_margin_interval,
)


def afternoon_rise_frame(days: int) -> pd.DataFrame:
    index = pd.date_range("2017-03-01 00:00", periods=days * 24, freq="h")
    rise = np.where(index.hour >= 12, 1.0, -1.0)
    return pd.DataFrame({TARGET_COLUMN: 20.0 + np.cumsum(rise)}, index=index)


def noisy_frame(days: int, seed: int = 0) -> pd.DataFrame:
    index = pd.date_range("2017-03-01 00:00", periods=days * 24, freq="h")
    values = np.random.default_rng(seed).normal(30.0, 2.0, len(index))
    return pd.DataFrame({TARGET_COLUMN: values}, index=index)


class RecordingPersistence:
    def __init__(self) -> None:
        self.fitted_until: pd.Timestamp | None = None

    def fit(self, history: pd.DataFrame) -> None:
        self.fitted_until = history.index.max()

    def predict(
        self, frame: pd.DataFrame, origins: pd.DatetimeIndex, horizons: tuple[int, ...]
    ) -> pd.DataFrame:
        current = frame[TARGET_COLUMN].reindex(origins).to_numpy()
        return pd.DataFrame({horizon: current for horizon in horizons}, index=origins)


def test_margin_is_quantile_of_past_rise_for_each_horizon() -> None:
    frame = afternoon_rise_frame(10)
    upper = PersistenceWithMargin(0.95)
    upper.fit(frame)
    origin = pd.DatetimeIndex([pd.Timestamp("2017-03-05 06:00")])

    margins = upper.predict(frame, origin, (1, 6)).iloc[0] - frame[TARGET_COLUMN].loc[origin[0]]

    assert margins.tolist() == pytest.approx([1.0, 6.0])


def test_hourly_margin_depends_on_target_hour() -> None:
    frame = afternoon_rise_frame(10)
    upper = PersistenceWithHourlyMargin(0.95)
    upper.fit(frame)
    morning = pd.Timestamp("2017-03-05 06:00")
    afternoon = pd.Timestamp("2017-03-05 14:00")

    forecast = upper.predict(frame, pd.DatetimeIndex([morning, afternoon]), (1,))

    assert forecast.loc[morning, 1] == pytest.approx(frame[TARGET_COLUMN].loc[morning] - 1.0)
    assert forecast.loc[afternoon, 1] == pytest.approx(frame[TARGET_COLUMN].loc[afternoon] + 1.0)


def test_hourly_margin_is_grouped_by_target_hour_not_origin_hour() -> None:
    frame = afternoon_rise_frame(10)
    upper = PersistenceWithHourlyMargin(0.95)
    upper.fit(frame)
    origins = pd.DatetimeIndex(["2017-03-05 22:00", "2017-03-05 06:00"])

    margins = upper.predict(frame, origins, (1, 6)).sub(frame[TARGET_COLUMN].loc[origins], axis=0)

    assert margins.loc[origins[0], 1] == pytest.approx(1.0)
    assert margins.loc[origins[1], 6] == pytest.approx(-4.0)


@pytest.mark.parametrize("upper_class", [PersistenceWithMargin, PersistenceWithHourlyMargin])
def test_margin_baselines_reject_quantile_outside_zero_and_one(upper_class: type) -> None:
    with pytest.raises(ValueError, match="0 と 1 の間"):
        upper_class(1.0)


@pytest.mark.parametrize("upper_class", [PersistenceWithMargin, PersistenceWithHourlyMargin])
def test_margin_baselines_reject_horizon_not_fitted(upper_class: type) -> None:
    frame = afternoon_rise_frame(10)
    upper = upper_class(0.95)
    upper.fit(frame)

    with pytest.raises(ValueError, match="余裕を求めていない"):
        upper.predict(frame, pd.DatetimeIndex(frame.index[100:101]), (48,))


@pytest.mark.parametrize("upper_class", [PersistenceWithMargin, PersistenceWithHourlyMargin])
def test_margin_baselines_ignore_target_after_origin(upper_class: type) -> None:
    frame = afternoon_rise_frame(10)
    upper: Forecaster = upper_class(0.95)
    upper.fit(frame.iloc[:120])
    origins = pd.DatetimeIndex(frame.index[150:151])
    changed = frame.copy()
    changed.loc[changed.index > origins[0], TARGET_COLUMN] = -999.0

    pd.testing.assert_frame_equal(
        upper.predict(frame, origins, (1, 12, 24)), upper.predict(changed, origins, (1, 12, 24))
    )


def test_calibration_fits_without_last_days_and_reaches_coverage_on_them() -> None:
    frame = noisy_frame(120)
    base = RecordingPersistence()
    calibrated = CoverageCalibrated(base, 0.95)

    calibrated.fit(frame)

    calibration_start = frame.index.max() - pd.Timedelta(days=CALIBRATION_DAYS)
    assert base.fitted_until == calibration_start
    origins = pd.DatetimeIndex(frame.index[frame.index > calibration_start])
    bounds = calibrated.predict(frame, origins, HORIZONS)
    actual = frame[TARGET_COLUMN].reindex(origins + pd.Timedelta(hours=6)).to_numpy()
    covered = pd.Series(actual <= bounds[6].to_numpy())[~np.isnan(actual)]
    assert covered.mean() == pytest.approx(0.95, abs=0.01)


def test_calibrated_upper_bound_ignores_target_after_origin() -> None:
    frame = noisy_frame(120)
    calibrated = CoverageCalibrated(PersistenceWithHourlyMargin(0.95), 0.95)
    calibrated.fit(frame.iloc[: 100 * 24])
    origins = pd.DatetimeIndex(frame.index[110 * 24 : 110 * 24 + 1])
    changed = frame.copy()
    changed.loc[changed.index > origins[0], TARGET_COLUMN] = -999.0

    pd.testing.assert_frame_equal(
        calibrated.predict(frame, origins, HORIZONS), calibrated.predict(changed, origins, HORIZONS)
    )


def test_calibration_offset_is_shortfall_at_each_horizon() -> None:
    index = pd.date_range("2017-03-01 00:00", periods=100 * 24, freq="h")
    frame = pd.DataFrame({TARGET_COLUMN: 0.1 * np.arange(len(index))}, index=index)
    calibrated = CoverageCalibrated(RecordingPersistence(), 0.95)

    calibrated.fit(frame)

    assert calibrated.offsets[1] == pytest.approx(0.1)
    assert calibrated.offsets[24] == pytest.approx(2.4)


def test_calibration_ignores_errors_before_the_last_days() -> None:
    frame = noisy_frame(120)
    old_hours = 40 * 24
    frame.iloc[:old_hours:2] += 50.0
    calibrated = CoverageCalibrated(RecordingPersistence(), 0.95)

    calibrated.fit(frame)

    assert max(calibrated.offsets.values()) < 10.0


def test_calibration_rejects_history_shorter_than_calibration_window() -> None:
    with pytest.raises(ValueError, match="より前の履歴が無い"):
        CoverageCalibrated(RecordingPersistence(), 0.95).fit(noisy_frame(CALIBRATION_DAYS - 1))


def test_calibrated_predict_before_fit_is_rejected() -> None:
    frame = noisy_frame(10)

    with pytest.raises(ValueError, match="補正量を求めていない"):
        CoverageCalibrated(RecordingPersistence(), 0.95).predict(
            frame, pd.DatetimeIndex(frame.index[:1]), (1,)
        )


def test_calibration_rejects_coverage_outside_zero_and_one() -> None:
    with pytest.raises(ValueError, match="0 と 1 の間"):
        CoverageCalibrated(RecordingPersistence(), 0.0)


def test_upper_bound_summary_reports_coverage_and_mean_margin() -> None:
    results = pd.DataFrame(
        {
            "horizon": [1, 1, 1, 1],
            "actual": [10.0, 10.0, 10.0, float("nan")],
            "upper": [11.0, 13.0, 9.0, 99.0],
        }
    )

    summary = upper_bound_summary(results, ["upper"])

    assert summary.loc[1, ("coverage", "upper")] == pytest.approx(2 / 3)
    assert summary.loc[1, ("margin", "upper")] == pytest.approx(1.0)


def test_margin_at_coverage_shifts_every_method_to_the_same_coverage() -> None:
    actual = np.arange(100.0)
    noise = np.tile([-1.0, 0.0, 1.0, 2.0], 25)
    results = pd.DataFrame(
        {
            "horizon": 1,
            "actual": actual,
            "tight": actual + noise,
            "tight_but_high": actual + noise + 5.0,
            "wide": actual + 3 * noise,
        }
    )

    margins = margin_at_coverage(results, ["tight", "tight_but_high", "wide"], 0.99)

    assert margins.loc[1, "tight"] == pytest.approx(1.5)
    assert margins.loc[1, "tight_but_high"] == pytest.approx(1.5)
    assert margins.loc[1, "wide"] == pytest.approx(4.5)


def test_weekly_bootstrap_interval_contains_mean_and_reflects_weekly_variation() -> None:
    origins = pd.date_range("2017-07-03", periods=20 * 7 * 24, freq="h")
    results = pd.DataFrame({"origin": origins, "horizon": 1})
    steady = pd.Series(-1.0, index=results.index)
    by_week = pd.Series(np.where(np.arange(len(origins)) // (7 * 24) % 2, 1.0, -1.0))

    steady_interval = weekly_bootstrap_interval(steady, results)
    varying_interval = weekly_bootstrap_interval(by_week, results)

    assert steady_interval.to_numpy() == pytest.approx(np.array([[-1.0, -1.0]]))
    assert varying_interval["low"].iloc[0] < -0.3
    assert varying_interval["high"].iloc[0] > 0.3


def test_margin_interval_ignores_offsets_and_reflects_the_difference_in_spread() -> None:
    origins = pd.date_range("2017-07-03", periods=20 * 7 * 24, freq="h")
    noise = np.random.default_rng(1).normal(size=len(origins))
    results = pd.DataFrame(
        {
            "origin": origins,
            "horizon": 1,
            "actual": 0.0,
            "wide": 3 * noise,
            "wide_but_high": 3 * noise + 5.0,
            "tight": noise,
        }
    )

    offset_only = weekly_bootstrap_margin_interval(results, "wide", "wide_but_high", 0.95).loc[1]
    narrower = weekly_bootstrap_margin_interval(results, "wide", "tight", 0.95).loc[1]
    observed = margin_at_coverage(results, ["wide", "tight"], 0.95).loc[1]

    assert offset_only.to_numpy() == pytest.approx([0.0, 0.0])
    assert narrower["low"] < observed["tight"] - observed["wide"] < narrower["high"]
    assert narrower["high"] < 0


def test_margin_interval_resamples_whole_weeks_within_each_horizon() -> None:
    origins = pd.date_range("2017-07-03", periods=20 * 7 * 24, freq="h")
    results = pd.DataFrame(
        {"origin": np.repeat(origins, 2), "horizon": np.tile([1, 2], len(origins))}
    )
    alternating = np.where(np.arange(len(results)) // (2 * 7 * 24) % 2, 1.0, -1.0)
    results["actual"] = 0.0
    results["flat"] = 1.0
    results["by_week"] = np.where(results["horizon"] == 2, alternating, 1.0)
    results.loc[::50, "actual"] = np.nan
    results.loc[1::50, "by_week"] = np.nan

    intervals = weekly_bootstrap_margin_interval(results, "flat", "by_week", 0.95)

    low, high = intervals.loc[2].to_numpy()
    assert intervals.loc[1].to_numpy() == pytest.approx([0.0, 0.0])
    assert low < 0.7
    assert high > 1.3
