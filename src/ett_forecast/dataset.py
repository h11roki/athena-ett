from pathlib import Path

import pandas as pd

LOAD_COLUMNS = ("HUFL", "HULL", "MUFL", "MULL", "LUFL", "LULL")
TARGET_COLUMN = "OT"
SAMPLING_INTERVAL = pd.Timedelta(hours=1)


class InvalidDatasetError(ValueError):
    pass


def load_hourly(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, parse_dates=["date"], index_col="date")
    missing = {*LOAD_COLUMNS, TARGET_COLUMN} - set(frame.columns)
    if missing:
        raise InvalidDatasetError(f"{path}: 列が足りない: {sorted(missing)}")
    if frame.empty:
        raise InvalidDatasetError(f"{path}: 行が無い")
    intervals = frame.index.to_series().diff().dropna()
    if not (intervals == SAMPLING_INTERVAL).all():
        raise InvalidDatasetError(f"{path}: 時刻が 1 時間間隔で並んでいない")
    if frame.isna().any().any():
        raise InvalidDatasetError(f"{path}: 欠損がある")
    return frame[[*LOAD_COLUMNS, TARGET_COLUMN]]
