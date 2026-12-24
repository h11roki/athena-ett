import numpy as np
import pandas as pd

from ett_forecast.dataset import HORIZONS, HOURS_PER_DAY, LOAD_COLUMNS, TARGET_COLUMN

APPARENT_POWER_SOURCES = {
    "H_APPARENT": ("HUFL", "HULL"),
    "M_APPARENT": ("MUFL", "MULL"),
    "L_APPARENT": ("LUFL", "LULL"),
}
LOAD_SOURCES = (*LOAD_COLUMNS, *APPARENT_POWER_SOURCES)
TARGET_LAGS = (1, 2, 3, 6, 12, 24)
PAST_WINDOW_HOURS = 24
LOOKBACK_HOURS = 2 * HOURS_PER_DAY

CURRENT_TARGET = "ot_now"
TARGET_CHANGE = "target_change"

CALENDAR_FEATURES = ["target_hour", "target_month", "target_day_of_year"]
PAST_TARGET_FEATURES = [
    *(f"ot_rise_since_{lag}h_ago" for lag in TARGET_LAGS),
    "ot_previous_day_minus_now",
    f"ot_mean_{PAST_WINDOW_HOURS}h_minus_now",
]
PAST_LOAD_FEATURES = [
    *(f"{source}_now" for source in LOAD_SOURCES),
    *(f"{source}_mean_{PAST_WINDOW_HOURS}h" for source in LOAD_SOURCES),
]
PLANNED_LOAD_FEATURES = [
    f"planned_{source}_{statistic}"
    for source in LOAD_SOURCES
    for statistic in ("mean", "max", "at_target")
]
FEATURES_WITHOUT_LOAD = [*CALENDAR_FEATURES, *PAST_TARGET_FEATURES]
FEATURES_WITHOUT_PLAN = [*FEATURES_WITHOUT_LOAD, *PAST_LOAD_FEATURES]
FEATURES_WITH_PLAN = [*FEATURES_WITHOUT_PLAN, *PLANNED_LOAD_FEATURES]


def build_rows(frame: pd.DataFrame, horizon: int) -> pd.DataFrame:
    if horizon not in HORIZONS:
        raise ValueError(f"予測の範囲は 1〜{HOURS_PER_DAY} 時間先でなければならない: {horizon}")
    loads = _with_apparent_power(frame)
    target = frame[TARGET_COLUMN]
    return _origin_features(target, loads).join(_horizon_features(target, loads, horizon))


def _with_apparent_power(frame: pd.DataFrame) -> pd.DataFrame:
    loads = frame[list(LOAD_COLUMNS)].copy()
    for name, (active, reactive) in APPARENT_POWER_SOURCES.items():
        loads[name] = np.hypot(frame[active], frame[reactive])
    return loads


def _origin_features(target: pd.Series, loads: pd.DataFrame) -> pd.DataFrame:
    columns = {CURRENT_TARGET: target}
    for lag in TARGET_LAGS:
        columns[f"ot_rise_since_{lag}h_ago"] = target - target.shift(lag)
    columns[f"ot_mean_{PAST_WINDOW_HOURS}h_minus_now"] = (
        target.rolling(PAST_WINDOW_HOURS, min_periods=1).mean() - target
    )
    for source in LOAD_SOURCES:
        columns[f"{source}_now"] = loads[source]
        columns[f"{source}_mean_{PAST_WINDOW_HOURS}h"] = (
            loads[source].rolling(PAST_WINDOW_HOURS, min_periods=1).mean()
        )
    return pd.DataFrame(columns)


def _horizon_features(target: pd.Series, loads: pd.DataFrame, horizon: int) -> pd.DataFrame:
    target_time = pd.DatetimeIndex(target.index) + pd.Timedelta(hours=horizon)
    columns: dict[str, object] = {
        "target_hour": target_time.hour,
        "target_month": target_time.month,
        "target_day_of_year": target_time.day_of_year,
        "ot_previous_day_minus_now": target.shift(HOURS_PER_DAY - horizon) - target,
        TARGET_CHANGE: target.shift(-horizon) - target,
    }
    for source in LOAD_SOURCES:
        upcoming = loads[source].rolling(horizon, min_periods=1)
        columns[f"planned_{source}_mean"] = upcoming.mean().shift(-horizon)
        columns[f"planned_{source}_max"] = upcoming.max().shift(-horizon)
        columns[f"planned_{source}_at_target"] = loads[source].shift(-horizon)
    return pd.DataFrame(columns, index=target.index)
