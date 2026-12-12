import numpy as np
import pandas as pd
import pytest

from ett_forecast.baselines import PersistenceWithHourlyMargin, PersistenceWithMargin
from ett_forecast.calibration import CALIBRATION_DAYS, CoverageCalibrated
from ett_forecast.dataset import HORIZONS, TARGET_COLUMN
from ett_forecast.evaluation import Forecaster, upper_bound_summary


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

    forecast = upper.predict(frame, origin, (1,))

    assert forecast.iloc[0, 0] == pytest.approx(frame[TARGET_COLUMN].loc[origin[0]] + 1.0)


def test_hourly_margin_depends_on_target_hour() -> None:
    frame = afternoon_rise_frame(10)
    upper = PersistenceWithHourlyMargin(0.95)
    upper.fit(frame)
    morning = pd.Timestamp("2017-03-05 06:00")
    afternoon = pd.Timestamp("2017-03-05 14:00")

    forecast = upper.predict(frame, pd.DatetimeIndex([morning, afternoon]), (1,))

    assert forecast.loc[morning, 1] == pytest.approx(frame[TARGET_COLUMN].loc[morning] - 1.0)
    assert forecast.loc[afternoon, 1] == pytest.approx(frame[TARGET_COLUMN].loc[afternoon] + 1.0)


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
