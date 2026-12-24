from pathlib import Path

import pandas as pd

TIMESTAMP_COLUMN = "date"
TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
LOAD_COLUMNS = ("HUFL", "HULL", "MUFL", "MULL", "LUFL", "LULL")
TARGET_COLUMN = "OT"
SAMPLING_INTERVAL = pd.Timedelta(hours=1)
HOURS_PER_DAY = 24
HORIZONS = tuple(range(1, HOURS_PER_DAY + 1))
TRANSFORMERS = (1, 2)


class InvalidDatasetError(ValueError):
    pass


def load_hourly(path: Path) -> pd.DataFrame:
    raw = pd.read_csv(path, dtype=str)
    missing = {TIMESTAMP_COLUMN, *LOAD_COLUMNS, TARGET_COLUMN} - set(raw.columns)
    if missing:
        raise InvalidDatasetError(f"{path}: 列が足りない: {sorted(missing)}")
    if raw.empty:
        raise InvalidDatasetError(f"{path}: 行が無い")

    try:
        timestamps = pd.to_datetime(raw[TIMESTAMP_COLUMN], format=TIMESTAMP_FORMAT)
    except ValueError as error:
        raise InvalidDatasetError(f"{path}: 読めない時刻がある") from error
    if timestamps.isna().any():
        raise InvalidDatasetError(f"{path}: 時刻が欠けている行がある")
    if not (timestamps.diff().iloc[1:] == SAMPLING_INTERVAL).all():
        raise InvalidDatasetError(f"{path}: 時刻が 1 時間間隔で並んでいない")

    try:
        values = raw[[*LOAD_COLUMNS, TARGET_COLUMN]].astype(float)
    except ValueError as error:
        raise InvalidDatasetError(f"{path}: 数値でない値がある") from error
    if values.isna().any().any():
        raise InvalidDatasetError(f"{path}: 欠損がある")

    return values.set_index(pd.DatetimeIndex(timestamps, name=TIMESTAMP_COLUMN))
