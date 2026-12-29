import pandas as pd
import pytest

from ett_forecast.cleaning import mask_unreliable_values
from ett_forecast.dataset import LOAD_COLUMNS, TARGET_COLUMN

START = "2016-07-30 00:00:00"


def hourly_frame(hours: int) -> pd.DataFrame:
    index = pd.date_range(START, periods=hours, freq="h", name="date")
    values = {
        column: [offset + step * 0.1 for step in range(hours)]
        for offset, column in enumerate([*LOAD_COLUMNS, TARGET_COLUMN], start=1)
    }
    return pd.DataFrame(values, index=index)


def test_keeps_values_that_change_every_hour() -> None:
    frame = hourly_frame(72)

    masked = mask_unreliable_values(frame)

    pd.testing.assert_frame_equal(masked, frame)


def test_masks_every_column_on_a_day_where_nothing_changes() -> None:
    frame = hourly_frame(72)
    filled_day = pd.DatetimeIndex(frame.index).normalize() == pd.Timestamp("2016-07-31")
    frame.loc[filled_day] = frame.loc[filled_day].iloc[0].to_numpy()

    masked = mask_unreliable_values(frame)

    assert masked.loc[filled_day].isna().all().all()
    assert masked.loc[~filled_day].notna().all().all()


def test_masks_load_stuck_at_nonzero_value_for_a_day() -> None:
    frame = hourly_frame(72)
    frame.loc[frame.index[10:34], "MUFL"] = 88.3

    masked = mask_unreliable_values(frame)

    assert masked["MUFL"].iloc[10:34].isna().all()
    assert masked["MUFL"].drop(frame.index[10:34]).notna().all()
    assert masked[TARGET_COLUMN].notna().all()


def test_keeps_load_that_stays_zero_for_a_day() -> None:
    frame = hourly_frame(72)
    frame.loc[frame.index[10:34], "LULL"] = 0.0

    masked = mask_unreliable_values(frame)

    assert (masked["LULL"].iloc[10:34] == 0).all()


def test_keeps_load_constant_for_less_than_a_day() -> None:
    frame = hourly_frame(72)
    frame.loc[frame.index[10:33], "MUFL"] = 88.3

    masked = mask_unreliable_values(frame)

    assert masked["MUFL"].notna().all()


def test_masks_target_stuck_for_twelve_hours() -> None:
    frame = hourly_frame(72)
    frame.loc[frame.index[5:17], TARGET_COLUMN] = 30.53

    masked = mask_unreliable_values(frame)

    assert masked[TARGET_COLUMN].iloc[5:17].isna().all()
    assert masked[TARGET_COLUMN].drop(frame.index[5:17]).notna().all()


def test_keeps_target_constant_for_eleven_hours() -> None:
    frame = hourly_frame(72)
    frame.loc[frame.index[5:16], TARGET_COLUMN] = 30.53

    masked = mask_unreliable_values(frame)

    assert masked[TARGET_COLUMN].notna().all()


def test_does_not_extend_filled_day_into_matching_hours_of_the_previous_day() -> None:
    frame = hourly_frame(72)
    filled_day = pd.DatetimeIndex(frame.index).normalize() == pd.Timestamp("2016-07-31")
    previous_evening = frame.index[21:24]
    frame.loc[filled_day] = frame.loc[filled_day].iloc[0].to_numpy()
    frame.loc[previous_evening] = frame.loc[filled_day].iloc[0].to_numpy()

    masked = mask_unreliable_values(frame)

    assert masked.loc[previous_evening].notna().all().all()


def test_masks_whole_row_at_single_hour_target_spike() -> None:
    frame = hourly_frame(72)
    frame.loc[frame.index[20], TARGET_COLUMN] = frame[TARGET_COLUMN].iloc[20] - 20.0

    masked = mask_unreliable_values(frame)

    assert masked.iloc[20].isna().all()
    assert masked.drop(frame.index[20]).notna().all().all()


@pytest.mark.parametrize(("height", "is_masked"), [(8.0, True), (7.5, False)])
def test_masks_spike_from_eight_degrees(height: float, is_masked: bool) -> None:
    frame = hourly_frame(72)
    frame[TARGET_COLUMN] = [20.0 + step % 2 for step in range(72)]
    frame.loc[frame.index[20], TARGET_COLUMN] = frame[TARGET_COLUMN].iloc[19] + height

    masked = mask_unreliable_values(frame)

    assert masked[TARGET_COLUMN].isna().iloc[20] == is_masked
    assert masked.drop(frame.index[20]).notna().all().all()


@pytest.mark.parametrize("step", [9.0, -9.0])
def test_keeps_change_that_continues_in_the_same_direction_for_two_hours(step: float) -> None:
    frame = hourly_frame(72)
    frame.loc[frame.index[20:], TARGET_COLUMN] += step
    frame.loc[frame.index[21:], TARGET_COLUMN] += step

    masked = mask_unreliable_values(frame)

    assert masked.notna().all().all()


def test_keeps_step_change_that_does_not_come_back() -> None:
    frame = hourly_frame(72)
    frame.loc[frame.index[20:], TARGET_COLUMN] += 10.0

    masked = mask_unreliable_values(frame)

    assert masked[TARGET_COLUMN].notna().all()
