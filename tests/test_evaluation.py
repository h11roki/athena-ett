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


def constant_forecaster(value: float) -> Forecaster:
    def forecast(frame: pd.DataFrame, fold: Fold) -> pd.DataFrame:
        return pd.DataFrame(value, index=fold.origins, columns=list(fold.horizons))

    return forecast


def test_monthly_folds_split_origins_by_calendar_month() -> None:
    index = pd.date_range("2017-06-30 00:00", "2017-08-01 23:00", freq="h")

    folds = monthly_folds(index, months=pd.period_range("2017-07", "2017-08", freq="M"))

    assert [fold.month for fold in folds] == list(pd.period_range("2017-07", "2017-08", freq="M"))
    assert folds[0].origins[0] == pd.Timestamp("2017-07-01 00:00")
    assert folds[0].origins[-1] == pd.Timestamp("2017-07-31 23:00")
    assert len(folds[0].origins) == 31 * 24
    assert folds[0].train_end == pd.Timestamp("2017-07-01 00:00")
    assert len(folds[1].origins) == 24


def test_backtest_aligns_actual_with_target_time() -> None:
    frame = frame_with_target("2017-07-01 00:00", 48)
    fold = Fold(
        month=pd.Period("2017-07", freq="M"),
        origins=pd.DatetimeIndex(frame.index[:2]),
        horizons=(1, 3),
    )

    results = backtest(frame, {"zero": constant_forecaster(0.0)}, [fold])

    first = results[(results["origin"] == frame.index[0]) & (results["horizon"] == 3)].iloc[0]
    assert first["target_time"] == pd.Timestamp("2017-07-01 03:00")
    assert first["actual"] == 3.0
    assert first["zero"] == 0.0
    assert len(results) == 4


def test_backtest_leaves_actual_missing_after_end_of_data() -> None:
    frame = frame_with_target("2017-07-01 00:00", 3)
    fold = Fold(
        month=pd.Period("2017-07", freq="M"),
        origins=pd.DatetimeIndex(frame.index[-1:]),
        horizons=(1,),
    )

    results = backtest(frame, {"zero": constant_forecaster(0.0)}, [fold])

    assert math.isnan(results["actual"].iloc[0])


def test_backtest_rejects_forecast_with_wrong_shape() -> None:
    frame = frame_with_target("2017-07-01 00:00", 48)
    fold = Fold(
        month=pd.Period("2017-07", freq="M"),
        origins=pd.DatetimeIndex(frame.index[:2]),
        horizons=(1, 3),
    )

    def missing_horizon(frame: pd.DataFrame, fold: Fold) -> pd.DataFrame:
        return pd.DataFrame(0.0, index=fold.origins, columns=[1])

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
