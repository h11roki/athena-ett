import math

import pandas as pd
import pytest

from ett_forecast.dataset import LOAD_COLUMNS, TARGET_COLUMN
from ett_forecast.features import (
    CURRENT_TARGET,
    FEATURES_WITH_PLAN,
    FEATURES_WITHOUT_PLAN,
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


def row_at(rows: pd.DataFrame, origin: str) -> pd.Series:
    return rows[rows.index == pd.Timestamp(origin)].iloc[0]


def test_builds_one_row_per_origin() -> None:
    frame = hourly_frame(48)

    rows = build_rows(frame, 3)

    assert rows.index.equals(frame.index)
    assert set(FEATURES_WITH_PLAN) <= set(rows.columns)


def test_calendar_features_use_target_time() -> None:
    row = row_at(build_rows(hourly_frame(48), 6), "2017-07-01 20:00")

    assert row["target_hour"] == 2
    assert row["target_month"] == 7
    assert row["target_day_of_year"] == 183


def test_features_without_plan_do_not_depend_on_load_after_origin() -> None:
    frame = hourly_frame(72)
    origin = "2017-07-02 06:00"
    changed = frame.copy()
    changed.loc[changed.index > pd.Timestamp(origin), list(LOAD_COLUMNS)] = -999.0

    original = row_at(build_rows(frame, 12), origin)
    after_change = row_at(build_rows(changed, 12), origin)

    pd.testing.assert_series_equal(
        original[FEATURES_WITHOUT_PLAN], after_change[FEATURES_WITHOUT_PLAN]
    )
    assert after_change["planned_HUFL_at_target"] == -999.0


def test_target_change_is_future_minus_current() -> None:
    rows = build_rows(hourly_frame(48), 6)

    row = row_at(rows, "2017-07-01 10:00")

    assert row[CURRENT_TARGET] == 20.0
    assert row[TARGET_CHANGE] == 6.0


def test_past_target_features_are_relative_to_current_value() -> None:
    rows = build_rows(hourly_frame(48), 6)

    row = row_at(rows, "2017-07-02 00:00")

    assert row["ot_rise_since_3h_ago"] == 3.0
    assert row["ot_rise_since_24h_ago"] == 24.0
    assert row["ot_previous_day_minus_now"] == -18.0
    assert row["ot_mean_24h_minus_now"] == pytest.approx(-11.5)


def test_planned_load_summarizes_hours_after_origin_up_to_target() -> None:
    rows = build_rows(hourly_frame(48), 3)

    row = row_at(rows, "2017-07-01 10:00")

    assert row["planned_HUFL_mean"] == pytest.approx(12.0)
    assert row["planned_HUFL_max"] == 13.0
    assert row["planned_HUFL_at_target"] == 13.0
    assert row["planned_H_APPARENT_at_target"] == pytest.approx(13.0)


def test_planned_load_is_missing_after_end_of_data() -> None:
    rows = build_rows(hourly_frame(48), 3)

    row = row_at(rows, "2017-07-02 23:00")

    assert math.isnan(row["planned_HUFL_at_target"])
    assert math.isnan(row[TARGET_CHANGE])


@pytest.mark.parametrize("horizon", [1, 12, 24])
def test_features_do_not_depend_on_target_after_origin(horizon: int) -> None:
    frame = hourly_frame(72)
    origin = "2017-07-02 06:00"
    changed = frame.copy()
    changed.loc[changed.index > pd.Timestamp(origin), TARGET_COLUMN] = -999.0

    pd.testing.assert_series_equal(
        row_at(build_rows(frame, horizon), origin)[FEATURES_WITH_PLAN],
        row_at(build_rows(changed, horizon), origin)[FEATURES_WITH_PLAN],
    )


@pytest.mark.parametrize("horizon", [25, 0])
def test_rejects_horizon_outside_one_day(horizon: int) -> None:
    with pytest.raises(ValueError, match="1〜24 時間先"):
        build_rows(hourly_frame(48), horizon)
