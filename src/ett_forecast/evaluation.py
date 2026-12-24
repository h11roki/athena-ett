from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

import numpy as np
import pandas as pd

from ett_forecast.dataset import HORIZONS, TARGET_COLUMN

EVALUATION_MONTHS = pd.period_range("2017-07", "2018-06", freq="M")
MEDIAN = 0.5
UPPER_BOUND_COVERAGE = 0.95
HIGH_TEMPERATURE_QUANTILE = 0.9
BOOTSTRAP_SAMPLES = 2000
BOOTSTRAP_INTERVAL = (0.025, 0.975)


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


def margin_at_coverage(results: pd.DataFrame, methods: list[str], coverage: float) -> pd.DataFrame:
    rows = results.dropna(subset=["actual", *methods])
    margins = rows[methods].sub(rows["actual"], axis=0).groupby(rows["horizon"])
    return margins.mean() - margins.quantile(1 - coverage)


def weekly_bootstrap_interval(difference: pd.Series, results: pd.DataFrame) -> pd.DataFrame:
    week = results["origin"].dt.to_period("W").rename("week")
    weekly = difference.groupby([results["horizon"], week]).agg(["sum", "count"])
    totals = weekly["sum"].unstack("week", fill_value=0)
    counts = weekly["count"].unstack("week", fill_value=0)
    drawn = _drawn_weeks(totals.shape[1])
    means = totals.to_numpy()[:, drawn].sum(axis=2) / counts.to_numpy()[:, drawn].sum(axis=2)
    low, high = np.quantile(means, BOOTSTRAP_INTERVAL, axis=1)
    return pd.DataFrame({"low": low, "high": high}, index=totals.index)


def weekly_bootstrap_margin_interval(
    results: pd.DataFrame, baseline: str, method: str, coverage: float
) -> pd.DataFrame:
    rows = results.dropna(subset=["actual", baseline, method])
    week_codes, weeks = pd.factorize(rows["origin"].dt.to_period("W"), sort=True)
    draws = [np.bincount(drawn, minlength=len(weeks)) for drawn in _drawn_weeks(len(weeks))]
    margins = rows[[baseline, method]].sub(rows["actual"], axis=0).to_numpy()
    intervals = {}
    for horizon, positions in rows.groupby("horizon").indices.items():
        horizon_margins, horizon_weeks = margins[positions], week_codes[positions]
        differences = []
        for draw in draws:
            resampled = np.repeat(horizon_margins, draw[horizon_weeks], axis=0)
            shifted = resampled.mean(axis=0) - np.quantile(resampled, 1 - coverage, axis=0)
            differences.append(shifted[1] - shifted[0])
        intervals[horizon] = np.quantile(differences, BOOTSTRAP_INTERVAL)
    return pd.DataFrame.from_dict(intervals, orient="index", columns=["low", "high"])


def high_temperature_threshold(frame: pd.DataFrame) -> float:
    return float(frame[TARGET_COLUMN].quantile(HIGH_TEMPERATURE_QUANTILE))


def _drawn_weeks(weeks: int) -> np.ndarray:
    return np.random.default_rng(0).integers(0, weeks, size=(BOOTSTRAP_SAMPLES, weeks))
