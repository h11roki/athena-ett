import pandas as pd

from ett_forecast.dataset import TARGET_COLUMN
from ett_forecast.evaluation import Fold

HOURS_PER_DAY = 24


def persistence(frame: pd.DataFrame, fold: Fold) -> pd.DataFrame:
    current = frame[TARGET_COLUMN].reindex(fold.origins).to_numpy()
    return pd.DataFrame({horizon: current for horizon in fold.horizons}, index=fold.origins)


def previous_day(frame: pd.DataFrame, fold: Fold) -> pd.DataFrame:
    target = frame[TARGET_COLUMN]
    if max(fold.horizons) > HOURS_PER_DAY:
        raise ValueError(f"前日同時刻の予測は {HOURS_PER_DAY} 時間先までしか作れない")
    return pd.DataFrame(
        {
            horizon: target.reindex(
                fold.origins + pd.Timedelta(hours=horizon - HOURS_PER_DAY)
            ).to_numpy()
            for horizon in fold.horizons
        },
        index=fold.origins,
    )
