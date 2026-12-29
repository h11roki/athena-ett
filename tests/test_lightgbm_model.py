import math

import numpy as np
import pandas as pd
import pytest

from ett_forecast.dataset import LOAD_COLUMNS, TARGET_COLUMN
from ett_forecast.features import FEATURES_WITH_PLAN
from ett_forecast.lightgbm_model import LightGBMForecaster

HORIZONS = (1, 6, 12)


def daily_cycle_frame(days: int) -> pd.DataFrame:
    index = pd.date_range("2017-06-01 00:00", periods=days * 24, freq="h")
    hour = index.hour.to_numpy()
    frame = pd.DataFrame({column: 1.0 for column in LOAD_COLUMNS}, index=index)
    frame["HUFL"] = 10.0 + 5.0 * np.cos(2 * np.pi * hour / 24)
    frame[TARGET_COLUMN] = 30.0 + 6.0 * np.sin(2 * np.pi * (hour - 9) / 24)
    return frame


def fitted_on_first_days(frame: pd.DataFrame, days: int) -> LightGBMForecaster:
    forecaster = LightGBMForecaster(FEATURES_WITH_PLAN)
    forecaster.fit(frame.iloc[: days * 24])
    return forecaster


def test_predict_returns_one_row_per_origin_and_one_column_per_horizon() -> None:
    frame = daily_cycle_frame(40)
    forecaster = fitted_on_first_days(frame, 30)
    origins = pd.DatetimeIndex(frame.index[30 * 24 : 30 * 24 + 5])

    forecast = forecaster.predict(frame, origins, HORIZONS)

    assert forecast.index.equals(origins)
    assert forecast.columns.equals(pd.Index(HORIZONS))


def test_learns_daily_cycle_better_than_persistence() -> None:
    frame = daily_cycle_frame(40)
    forecaster = fitted_on_first_days(frame, 30)
    origins = pd.DatetimeIndex(frame.index[30 * 24 : 38 * 24])

    forecast = forecaster.predict(frame, origins, HORIZONS)

    actual = frame[TARGET_COLUMN].reindex(origins + pd.Timedelta(hours=6)).to_numpy()
    current = frame[TARGET_COLUMN].reindex(origins).to_numpy()
    model_error = np.abs(forecast[6].to_numpy() - actual).mean()
    persistence_error = np.abs(current - actual).mean()
    assert model_error < persistence_error / 2


def test_fits_a_separate_model_for_each_horizon() -> None:
    frame = daily_cycle_frame(40)
    forecaster = fitted_on_first_days(frame, 30)
    origins = pd.DatetimeIndex(frame.index[30 * 24 : 38 * 24])

    forecast = forecaster.predict(frame, origins, HORIZONS)

    for horizon in HORIZONS:
        actual = frame[TARGET_COLUMN].reindex(origins + pd.Timedelta(hours=horizon)).to_numpy()
        assert np.abs(forecast[horizon].to_numpy() - actual).mean() < 0.5


def test_forecast_is_missing_when_current_target_is_missing() -> None:
    frame = daily_cycle_frame(40)
    forecaster = fitted_on_first_days(frame, 30)
    origin = frame.index[31 * 24]
    frame.loc[origin, TARGET_COLUMN] = float("nan")

    forecast = forecaster.predict(frame, pd.DatetimeIndex([origin]), HORIZONS)

    assert all(math.isnan(value) for value in forecast.iloc[0])


def test_forecast_ignores_target_after_origin() -> None:
    frame = daily_cycle_frame(40)
    forecaster = fitted_on_first_days(frame, 30)
    origins = pd.DatetimeIndex(frame.index[31 * 24 : 31 * 24 + 1])
    changed = frame.copy()
    changed.loc[changed.index > origins[0], TARGET_COLUMN] = -999.0

    original = forecaster.predict(frame, origins, HORIZONS)
    after_change = forecaster.predict(changed, origins, HORIZONS)

    pd.testing.assert_frame_equal(original, after_change)


def test_forecast_does_not_depend_on_which_origins_are_requested_together() -> None:
    frame = daily_cycle_frame(40)
    frame[TARGET_COLUMN] += np.random.default_rng(0).normal(0.0, 0.3, len(frame)).cumsum()
    forecaster = fitted_on_first_days(frame, 30)
    origins = pd.DatetimeIndex(frame.index[30 * 24 : 32 * 24])

    together = forecaster.predict(frame, origins, HORIZONS)
    alone = forecaster.predict(frame, origins[24:25], HORIZONS)

    pd.testing.assert_frame_equal(alone, together.iloc[24:25])


def test_predict_before_fit_is_rejected() -> None:
    frame = daily_cycle_frame(3)

    with pytest.raises(RuntimeError, match="fit"):
        LightGBMForecaster(FEATURES_WITH_PLAN).predict(
            frame, pd.DatetimeIndex(frame.index[24:25]), HORIZONS
        )


def test_predict_with_no_origins_returns_empty_forecast() -> None:
    frame = daily_cycle_frame(40)
    forecaster = fitted_on_first_days(frame, 30)

    forecast = forecaster.predict(frame, pd.DatetimeIndex([]), HORIZONS)

    assert forecast.empty
    assert forecast.columns.equals(pd.Index(HORIZONS))


def test_predict_rejects_horizon_beyond_a_day() -> None:
    frame = daily_cycle_frame(40)
    forecaster = fitted_on_first_days(frame, 30)

    with pytest.raises(ValueError, match="学習していない"):
        forecaster.predict(frame, pd.DatetimeIndex(frame.index[31 * 24 : 31 * 24 + 1]), (1, 48))


def test_upper_quantile_forecast_lies_above_median_forecast() -> None:
    frame = daily_cycle_frame(40)
    frame[TARGET_COLUMN] += np.random.default_rng(0).normal(0.0, 1.0, len(frame))
    median = LightGBMForecaster(FEATURES_WITH_PLAN)
    upper = LightGBMForecaster(FEATURES_WITH_PLAN, quantile=0.95)
    median.fit(frame.iloc[: 30 * 24])
    upper.fit(frame.iloc[: 30 * 24])
    origins = pd.DatetimeIndex(frame.index[30 * 24 : 38 * 24])

    above = upper.predict(frame, origins, HORIZONS) > median.predict(frame, origins, HORIZONS)

    assert above.to_numpy().mean() > 0.95


def test_rejects_quantile_outside_zero_and_one() -> None:
    with pytest.raises(ValueError, match="0 と 1 の間"):
        LightGBMForecaster(FEATURES_WITH_PLAN, quantile=1.5)
