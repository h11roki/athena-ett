import pandas as pd

from ett_forecast.dataset import HOURS_PER_DAY, TARGET_COLUMN


class Persistence:
    def fit(self, history: pd.DataFrame) -> None:
        pass

    def predict(
        self, frame: pd.DataFrame, origins: pd.DatetimeIndex, horizons: tuple[int, ...]
    ) -> pd.DataFrame:
        current = frame[TARGET_COLUMN].reindex(origins).to_numpy()
        return pd.DataFrame({horizon: current for horizon in horizons}, index=origins)


class PreviousDay:
    def fit(self, history: pd.DataFrame) -> None:
        pass

    def predict(
        self, frame: pd.DataFrame, origins: pd.DatetimeIndex, horizons: tuple[int, ...]
    ) -> pd.DataFrame:
        if not horizons or not all(1 <= horizon <= HOURS_PER_DAY for horizon in horizons):
            raise ValueError(f"前日同時刻の予測は 1〜{HOURS_PER_DAY} 時間先でしか作れない")
        target = frame[TARGET_COLUMN]
        return pd.DataFrame(
            {
                horizon: target.reindex(
                    origins + pd.Timedelta(hours=horizon - HOURS_PER_DAY)
                ).to_numpy()
                for horizon in horizons
            },
            index=origins,
        )
