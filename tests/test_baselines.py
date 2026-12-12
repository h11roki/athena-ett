import pandas as pd
import pytest

from ett_forecast.baselines import Persistence, PreviousDay
from ett_forecast.dataset import TARGET_COLUMN
from ett_forecast.evaluation import Forecaster


def frame_with_target(hours: int) -> pd.DataFrame:
    index = pd.date_range("2017-06-30 00:00", periods=hours, freq="h")
    return pd.DataFrame({TARGET_COLUMN: [float(step) for step in range(hours)]}, index=index)


def origins_at(frame: pd.DataFrame, positions: slice) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(frame.index[positions])


def test_persistence_repeats_current_value_for_every_horizon() -> None:
    frame = frame_with_target(72)
    origins = origins_at(frame, slice(24, 27))

    forecast = Persistence().predict(frame, origins, (1, 6, 24))

    assert forecast.index.equals(origins)
    assert forecast.loc[origins[0]].to_numpy().tolist() == [24.0, 24.0, 24.0]


def test_previous_day_uses_value_twenty_four_hours_before_target() -> None:
    frame = frame_with_target(72)
    origins = origins_at(frame, slice(30, 31))

    forecast = PreviousDay().predict(frame, origins, (1, 6, 24))

    assert forecast.loc[origins[0]].to_numpy().tolist() == [7.0, 12.0, 30.0]


def test_previous_day_is_missing_when_source_hour_is_before_data() -> None:
    frame = frame_with_target(72)

    forecast = PreviousDay().predict(frame, origins_at(frame, slice(0, 1)), (1,))

    assert forecast.isna().all().all()


@pytest.mark.parametrize("horizons", [(25,), (0,), ()], ids=["beyond_a_day", "zero", "empty"])
def test_previous_day_rejects_horizons_outside_one_day(horizons: tuple[int, ...]) -> None:
    frame = frame_with_target(72)

    with pytest.raises(ValueError, match="1〜24 時間先"):
        PreviousDay().predict(frame, origins_at(frame, slice(30, 31)), horizons)


@pytest.mark.parametrize(
    "forecaster", [Persistence(), PreviousDay()], ids=["persistence", "previous_day"]
)
def test_baselines_ignore_target_after_origin(forecaster: Forecaster) -> None:
    frame = frame_with_target(72)
    origins = origins_at(frame, slice(30, 31))
    future_changed = frame.copy()
    future_changed.loc[future_changed.index > origins[0], TARGET_COLUMN] = -999.0

    original = forecaster.predict(frame, origins, (1, 12, 24))
    changed = forecaster.predict(future_changed, origins, (1, 12, 24))

    pd.testing.assert_frame_equal(original, changed)
