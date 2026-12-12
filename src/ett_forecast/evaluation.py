from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

import pandas as pd

from ett_forecast.dataset import HORIZONS, TARGET_COLUMN

EVALUATION_MONTHS = pd.period_range("2017-07", "2018-06", freq="M")
HIGH_TEMPERATURE_QUANTILE = 0.9


class Forecaster(Protocol):
    def fit(self, history: pd.DataFrame) -> None: ...

    def predict(
        self, frame: pd.DataFrame, origins: pd.DatetimeIndex, horizons: tuple[int, ...]
    ) -> pd.DataFrame: ...


@dataclass(frozen=True)
class Fold:
    month: pd.Period
    origins: pd.DatetimeIndex
    horizons: tuple[int, ...]

    @property
    def train_end(self) -> pd.Timestamp:
        return self.month.start_time


class InvalidForecastError(ValueError):
    pass


def monthly_folds(
    index: pd.DatetimeIndex,
    months: pd.PeriodIndex = EVALUATION_MONTHS,
    horizons: tuple[int, ...] = HORIZONS,
) -> list[Fold]:
    return [
        Fold(month=month, origins=index[index.to_period("M") == month], horizons=horizons)
        for month in months
    ]


def backtest(
    frame: pd.DataFrame, forecasters: Mapping[str, Forecaster], folds: list[Fold]
) -> pd.DataFrame:
    target = frame[TARGET_COLUMN]
    fold_results = []
    for fold in folds:
        history = frame[frame.index < fold.train_end]
        predictions = {}
        for name, forecaster in forecasters.items():
            forecaster.fit(history)
            forecast = forecaster.predict(frame, fold.origins, fold.horizons)
            if not (
                forecast.index.equals(fold.origins)
                and forecast.columns.equals(pd.Index(fold.horizons))
            ):
                raise InvalidForecastError(f"{name}: 予測の行が起点と、列が予測の範囲と合わない")
            predictions[name] = forecast.stack()
        result = pd.DataFrame(predictions).rename_axis(["origin", "horizon"]).reset_index()
        result["target_time"] = result["origin"] + pd.to_timedelta(result["horizon"], unit="h")
        result["actual"] = target.reindex(result["target_time"]).to_numpy()
        result["month"] = str(fold.month)
        fold_results.append(result)
    columns = ["month", "origin", "horizon", "target_time", "actual", *forecasters]
    return pd.concat(fold_results, ignore_index=True)[columns]


def mae_by_horizon(results: pd.DataFrame, methods: list[str]) -> pd.DataFrame:
    rows = results.dropna(subset=["actual", *methods])
    errors = rows[methods].sub(rows["actual"], axis=0).abs()
    return errors.groupby(rows["horizon"]).mean()


def upper_bound_summary(results: pd.DataFrame, methods: list[str]) -> pd.DataFrame:
    rows = results.dropna(subset=["actual", *methods])
    covered = rows[methods].ge(rows["actual"], axis=0).astype(float)
    margin = rows[methods].sub(rows["actual"], axis=0)
    return pd.concat(
        {
            "coverage": covered.groupby(rows["horizon"]).mean(),
            "margin": margin.groupby(rows["horizon"]).mean(),
        },
        axis=1,
    )


def high_temperature_threshold(frame: pd.DataFrame) -> float:
    return float(frame[TARGET_COLUMN].quantile(HIGH_TEMPERATURE_QUANTILE))
