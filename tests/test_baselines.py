import pandas as pd
import pytest

from ett_forecast.baselines import persistence, previous_day
from ett_forecast.dataset import TARGET_COLUMN
from ett_forecast.evaluation import Fold


def frame_with_target(hours: int) -> pd.DataFrame:
    index = pd.date_range("2017-06-30 00:00", periods=hours, freq="h")
    return pd.DataFrame({TARGET_COLUMN: [float(step) for step in range(hours)]}, index=index)


def fold_for(frame: pd.DataFrame, origin_positions: slice, horizons: tuple[int, ...]) -> Fold:
    origins = pd.DatetimeIndex(frame.index[origin_positions])
    return Fold(month=pd.Period("2017-07", freq="M"), origins=origins, horizons=horizons)


def test_persistence_repeats_current_value_for_every_horizon() -> None:
    frame = frame_with_target(72)
    fold = fold_for(frame, slice(24, 27), (1, 6, 24))

    forecast = persistence(frame, fold)

    assert forecast.index.equals(fold.origins)
    assert forecast.loc[fold.origins[0]].to_numpy().tolist() == [24.0, 24.0, 24.0]


def test_previous_day_uses_value_twenty_four_hours_before_target() -> None:
    frame = frame_with_target(72)
    fold = fold_for(frame, slice(30, 31), (1, 6, 24))

    forecast = previous_day(frame, fold)

    assert forecast.loc[fold.origins[0]].to_numpy().tolist() == [7.0, 12.0, 30.0]


def test_previous_day_is_missing_when_source_hour_is_before_data() -> None:
    frame = frame_with_target(72)
    fold = fold_for(frame, slice(0, 1), (1,))

    forecast = previous_day(frame, fold)

    assert forecast.isna().all().all()


def test_previous_day_rejects_horizon_beyond_a_day() -> None:
    frame = frame_with_target(72)
    fold = fold_for(frame, slice(30, 31), (25,))

    with pytest.raises(ValueError, match="24 時間先まで"):
        previous_day(frame, fold)
