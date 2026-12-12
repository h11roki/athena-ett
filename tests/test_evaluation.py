import math

import pandas as pd
import pytest

from ett_forecast.dataset import TARGET_COLUMN
from ett_forecast.evaluation import (
    Fold,
    Forecaster,
    InvalidForecastError,
    backtest,
    high_temperature_threshold,
    mae_by_horizon,
    monthly_folds,
)


def frame_with_target(start: str, hours: int) -> pd.DataFrame:
    index = pd.date_range(start, periods=hours, freq="h")
    return pd.DataFrame({TARGET_COLUMN: [float(step) for step in range(hours)]}, index=index)


class ConstantForecaster:
    def __init__(self, value: float, columns: list[int] | None = None) -> None:
        self.value = value
        self.columns = columns
        self.histories: list[pd.DataFrame] = []

    def fit(self, history: pd.DataFrame) -> None:
        self.histories.append(history)

    def predict(
        self, frame: pd.DataFrame, origins: pd.DatetimeIndex, horizons: tuple[int, ...]
    ) -> pd.DataFrame:
        columns = self.columns if self.columns is not None else list(horizons)
        return pd.DataFrame(self.value, index=origins, columns=columns)


def july_fold(frame: pd.DataFrame, origin_positions: slice, horizons: tuple[int, ...]) -> Fold:
    return Fold(
        month=pd.Period("2017-07", freq="M"),
        origins=pd.DatetimeIndex(frame.index[origin_positions]),
        horizons=horizons,
    )


def test_monthly_folds_split_origins_by_calendar_month() -> None:
    index = pd.date_range("2017-06-30 00:00", "2017-08-01 23:00", freq="h")

    folds = monthly_folds(index, months=pd.period_range("2017-07", "2017-08", freq="M"))

    assert [fold.month for fold in folds] == list(pd.period_range("2017-07", "2017-08", freq="M"))
    assert folds[0].origins[0] == pd.Timestamp("2017-07-01 00:00")
    assert folds[0].origins[-1] == pd.Timestamp("2017-07-31 23:00")
    assert len(folds[0].origins) == 31 * 24
    assert folds[0].train_end == pd.Timestamp("2017-07-01 00:00")
    assert len(folds[1].origins) == 24


def test_backtest_fits_only_on_data_before_the_evaluated_month() -> None:
    frame = frame_with_target("2017-06-30 00:00", 72)
    forecaster = ConstantForecaster(0.0)
    fold = july_fold(frame, slice(24, 26), (1,))

    backtest(frame, {"zero": forecaster}, [fold])

    history = forecaster.histories[0]
    assert history.index.max() == pd.Timestamp("2017-06-30 23:00")
    assert len(history) == 24


def test_backtest_aligns_actual_with_target_time() -> None:
    frame = frame_with_target("2017-07-01 00:00", 48)
    fold = july_fold(frame, slice(0, 2), (1, 3))

    results = backtest(frame, {"zero": ConstantForecaster(0.0)}, [fold])

    first = results[(results["origin"] == frame.index[0]) & (results["horizon"] == 3)].iloc[0]
    assert first["target_time"] == pd.Timestamp("2017-07-01 03:00")
    assert first["actual"] == 3.0
    assert first["zero"] == 0.0
    assert len(results) == 4


def test_backtest_keeps_missing_forecasts_as_rows() -> None:
    frame = frame_with_target("2017-07-01 00:00", 48)
    fold = july_fold(frame, slice(0, 2), (1, 3))

    results = backtest(frame, {"missing": ConstantForecaster(float("nan"))}, [fold])

    assert len(results) == 4
    assert results["missing"].isna().all()


def test_backtest_leaves_actual_missing_after_end_of_data() -> None:
    frame = frame_with_target("2017-07-01 00:00", 3)
    fold = july_fold(frame, slice(-1, None), (1,))

    results = backtest(frame, {"zero": ConstantForecaster(0.0)}, [fold])

    assert math.isnan(results["actual"].iloc[0])


def test_backtest_rejects_forecast_with_wrong_shape() -> None:
    frame = frame_with_target("2017-07-01 00:00", 48)
    fold = july_fold(frame, slice(0, 2), (1, 3))
    missing_horizon: Forecaster = ConstantForecaster(0.0, columns=[1])

    with pytest.raises(InvalidForecastError, match="missing_horizon"):
        backtest(frame, {"missing_horizon": missing_horizon}, [fold])


def test_mae_by_horizon_uses_only_rows_every_method_can_score() -> None:
    results = pd.DataFrame(
        {
            "horizon": [1, 1, 1],
            "actual": [10.0, 10.0, float("nan")],
            "a": [11.0, 13.0, 0.0],
            "b": [12.0, float("nan"), 0.0],
        }
    )

    mae = mae_by_horizon(results, ["a", "b"])

    assert mae.loc[1, "a"] == 1.0
    assert mae.loc[1, "b"] == 2.0


def test_high_temperature_threshold_is_ninetieth_percentile() -> None:
    frame = frame_with_target("2017-07-01 00:00", 101)

    assert high_temperature_threshold(frame) == pytest.approx(90.0)
