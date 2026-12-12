import math

import pandas as pd
import pytest

from ett_forecast.dataset import LOAD_COLUMNS, TARGET_COLUMN
from ett_forecast.features import (
    CURRENT_TARGET,
    FEATURES_WITH_PLAN,
    TARGET_CHANGE,
    build_rows,
)


def hourly_frame(hours: int) -> pd.DataFrame:
    index = pd.date_range("2017-07-01 00:00", periods=hours, freq="h")
    frame = pd.DataFrame({column: 0.0 for column in LOAD_COLUMNS}, index=index)
    frame["HUFL"] = [float(step) for step in range(hours)]
    frame["HULL"] = 0.0
    frame[TARGET_COLUMN] = [10.0 + step for step in range(hours)]
    return frame


def row_at(rows: pd.DataFrame, origin: str, horizon: int) -> pd.Series:
    return rows[(rows.index == pd.Timestamp(origin)) & (rows["horizon"] == horizon)].iloc[0]


def test_builds_one_row_per_origin_and_horizon() -> None:
    frame = hourly_frame(48)

    rows = build_rows(frame, (1, 2, 3))

    assert len(rows) == 48 * 3
    assert set(FEATURES_WITH_PLAN) <= set(rows.columns)


def test_target_change_is_future_minus_current() -> None:
    rows = build_rows(hourly_frame(48), (6,))

    row = row_at(rows, "2017-07-01 10:00", 6)

    assert row[CURRENT_TARGET] == 20.0
    assert row[TARGET_CHANGE] == 6.0


def test_past_target_features_are_relative_to_current_value() -> None:
    rows = build_rows(hourly_frame(48), (6,))

    row = row_at(rows, "2017-07-02 00:00", 6)

    assert row["ot_rise_since_3h_ago"] == 3.0
    assert row["ot_rise_since_24h_ago"] == 24.0
    assert row["ot_previous_day_minus_now"] == -18.0
    assert row["ot_mean_24h_minus_now"] == pytest.approx(-11.5)


def test_planned_load_summarizes_hours_after_origin_up_to_target() -> None:
    rows = build_rows(hourly_frame(48), (3,))

    row = row_at(rows, "2017-07-01 10:00", 3)

    assert row["planned_HUFL_mean"] == pytest.approx(12.0)
    assert row["planned_HUFL_max"] == 13.0
    assert row["planned_HUFL_at_target"] == 13.0
    assert row["planned_H_APPARENT_at_target"] == pytest.approx(13.0)


def test_planned_load_is_missing_after_end_of_data() -> None:
    rows = build_rows(hourly_frame(48), (3,))

    row = row_at(rows, "2017-07-02 23:00", 3)

    assert math.isnan(row["planned_HUFL_at_target"])
    assert math.isnan(row[TARGET_CHANGE])


def test_features_do_not_depend_on_target_after_origin() -> None:
    frame = hourly_frame(72)
    origin = pd.Timestamp("2017-07-02 06:00")
    changed = frame.copy()
    changed.loc[changed.index > origin, TARGET_COLUMN] = -999.0

    original = build_rows(frame, (1, 12, 24))
    after_change = build_rows(changed, (1, 12, 24))

    pd.testing.assert_frame_equal(
        original[original.index == origin][FEATURES_WITH_PLAN],
        after_change[after_change.index == origin][FEATURES_WITH_PLAN],
    )


@pytest.mark.parametrize("horizons", [(25,), (0,), ()], ids=["beyond_a_day", "zero", "empty"])
def test_rejects_horizons_outside_one_day(horizons: tuple[int, ...]) -> None:
    with pytest.raises(ValueError, match="1〜24 時間先"):
        build_rows(hourly_frame(48), horizons)
