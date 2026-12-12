from pathlib import Path

import pandas as pd
import pytest

from ett_forecast.dataset import (
    LOAD_COLUMNS,
    TARGET_COLUMN,
    InvalidDatasetError,
    load_hourly,
)

HEADER = "date,HUFL,HULL,MUFL,MULL,LUFL,LULL,OT"


def write_csv(tmp_path: Path, rows: list[str], header: str = HEADER) -> Path:
    path = tmp_path / "ETTh.csv"
    path.write_text("\n".join([header, *rows]) + "\n")
    return path


def test_load_hourly_indexes_by_timestamp_and_keeps_negative_loads(tmp_path: Path) -> None:
    path = write_csv(
        tmp_path,
        [
            "2016-07-01 00:00:00,5.8,2.0,1.6,0.5,4.2,1.3,30.5",
            "2016-07-01 01:00:00,-1.6,2.1,1.5,0.4,4.1,1.4,27.8",
        ],
    )

    frame = load_hourly(path)

    assert list(frame.columns) == [*LOAD_COLUMNS, TARGET_COLUMN]
    assert frame.index[0] == pd.Timestamp("2016-07-01 00:00:00")
    assert frame.loc["2016-07-01 01:00:00", "HUFL"] == pytest.approx(-1.6)


def test_load_hourly_rejects_missing_column(tmp_path: Path) -> None:
    path = write_csv(
        tmp_path,
        ["2016-07-01 00:00:00,5.8,2.0,1.6,0.5,4.2,1.3"],
        header="date,HUFL,HULL,MUFL,MULL,LUFL,LULL",
    )

    with pytest.raises(InvalidDatasetError, match="OT"):
        load_hourly(path)


def test_load_hourly_rejects_header_only_file(tmp_path: Path) -> None:
    path = write_csv(tmp_path, [])

    with pytest.raises(InvalidDatasetError, match="行が無い"):
        load_hourly(path)


@pytest.mark.parametrize(
    "second_timestamp",
    ["2016-07-01 02:00:00", "2016-07-01 00:00:00", "2016-07-01 00:15:00"],
    ids=["gap", "duplicate", "fifteen_minutes"],
)
def test_load_hourly_rejects_irregular_interval(tmp_path: Path, second_timestamp: str) -> None:
    path = write_csv(
        tmp_path,
        [
            "2016-07-01 00:00:00,5.8,2.0,1.6,0.5,4.2,1.3,30.5",
            f"{second_timestamp},5.7,2.1,1.5,0.4,4.1,1.4,27.8",
        ],
    )

    with pytest.raises(InvalidDatasetError, match="1 時間間隔"):
        load_hourly(path)


def test_load_hourly_rejects_missing_value(tmp_path: Path) -> None:
    path = write_csv(
        tmp_path,
        [
            "2016-07-01 00:00:00,5.8,2.0,1.6,0.5,4.2,1.3,30.5",
            "2016-07-01 01:00:00,5.7,2.1,1.5,0.4,4.1,1.4,",
        ],
    )

    with pytest.raises(InvalidDatasetError, match="欠損"):
        load_hourly(path)
