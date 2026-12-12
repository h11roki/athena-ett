import pandas as pd

from ett_forecast.dataset import LOAD_COLUMNS, TARGET_COLUMN

HOURS_PER_DAY = 24
STUCK_LOAD_MIN_HOURS = 24
STUCK_TARGET_MIN_HOURS = 12
TARGET_SPIKE_MIN_DEGREES = 8.0


def mask_unreliable_values(frame: pd.DataFrame) -> pd.DataFrame:
    masked = frame.copy()
    masked.loc[filled_days(frame)] = float("nan")

    target = masked[TARGET_COLUMN]
    spike = _is_spike(target, TARGET_SPIKE_MIN_DEGREES)
    stuck_target = _in_constant_run(target, STUCK_TARGET_MIN_HOURS)
    stuck_loads = {
        column: _in_constant_run(masked[column], STUCK_LOAD_MIN_HOURS) & masked[column].ne(0)
        for column in LOAD_COLUMNS
    }

    masked.loc[spike] = float("nan")
    masked.loc[stuck_target, TARGET_COLUMN] = float("nan")
    for column, stuck in stuck_loads.items():
        masked.loc[stuck, column] = float("nan")
    return masked


def filled_days(frame: pd.DataFrame) -> pd.Series:
    day = pd.Series(pd.DatetimeIndex(frame.index).normalize(), index=frame.index)
    by_day = frame.groupby(day)
    constant_all_day = by_day.transform("nunique").eq(1).all(axis=1)
    full_day = by_day[TARGET_COLUMN].transform("size").eq(HOURS_PER_DAY)
    return constant_all_day & full_day


def _in_constant_run(series: pd.Series, min_length: int) -> pd.Series:
    run_id = series.ne(series.shift()).cumsum()
    return series.groupby(run_id).transform("size").ge(min_length) & series.notna()


def _is_spike(series: pd.Series, min_difference: float) -> pd.Series:
    from_previous = (series - series.shift(1)).abs()
    to_next = (series - series.shift(-1)).abs()
    return from_previous.ge(min_difference) & to_next.ge(min_difference)
