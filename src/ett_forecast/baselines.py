import pandas as pd

from ett_forecast.dataset import HORIZONS, HOURS_PER_DAY, TARGET_COLUMN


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


def _validated_quantile(quantile: float) -> float:
    if not 0 < quantile < 1:
        raise ValueError(f"分位点は 0 と 1 の間でなければならない: {quantile}")
    return quantile


class PersistenceWithMargin:
    def __init__(self, quantile: float) -> None:
        self.quantile = _validated_quantile(quantile)
        self.margins: dict[int, float] = {}

    def fit(self, history: pd.DataFrame) -> None:
        target = history[TARGET_COLUMN]
        self.margins = {
            horizon: float((target.shift(-horizon) - target).quantile(self.quantile))
            for horizon in HORIZONS
        }

    def predict(
        self, frame: pd.DataFrame, origins: pd.DatetimeIndex, horizons: tuple[int, ...]
    ) -> pd.DataFrame:
        if not set(horizons) <= set(self.margins):
            raise ValueError(f"fit で余裕を求めていない予測の範囲がある: {horizons}")
        current = frame[TARGET_COLUMN].reindex(origins).to_numpy()
        return pd.DataFrame(
            {horizon: current + self.margins[horizon] for horizon in horizons}, index=origins
        )


class PersistenceWithHourlyMargin:
    def __init__(self, quantile: float) -> None:
        self.quantile = _validated_quantile(quantile)
        self.margins = pd.DataFrame()

    def fit(self, history: pd.DataFrame) -> None:
        target = history[TARGET_COLUMN]
        index = pd.DatetimeIndex(target.index)
        self.margins = pd.DataFrame(
            {
                horizon: (target.shift(-horizon) - target)
                .groupby((index + pd.Timedelta(hours=horizon)).hour)
                .quantile(self.quantile)
                for horizon in HORIZONS
            }
        ).reindex(range(HOURS_PER_DAY))

    def predict(
        self, frame: pd.DataFrame, origins: pd.DatetimeIndex, horizons: tuple[int, ...]
    ) -> pd.DataFrame:
        if not set(horizons) <= set(self.margins.columns):
            raise ValueError(f"fit で余裕を求めていない予測の範囲がある: {horizons}")
        current = frame[TARGET_COLUMN].reindex(origins).to_numpy()
        return pd.DataFrame(
            {
                horizon: current
                + self.margins[horizon]
                .reindex((origins + pd.Timedelta(hours=horizon)).hour)
                .to_numpy()
                for horizon in horizons
            },
            index=origins,
        )
