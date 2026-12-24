import argparse
from pathlib import Path

import pandas as pd

from ett_forecast.baselines import (
    Persistence,
    PersistenceWithHourlyMargin,
    PersistenceWithMargin,
    PreviousDay,
)
from ett_forecast.calibration import CoverageCalibrated
from ett_forecast.cleaning import mask_unreliable_values
from ett_forecast.dataset import TRANSFORMERS, load_hourly
from ett_forecast.evaluation import (
    MEDIAN,
    UPPER_BOUND_COVERAGE,
    Forecaster,
    backtest,
    high_temperature_threshold,
    mae_by_horizon,
    monthly_folds,
    upper_bound_summary,
)
from ett_forecast.features import (
    FEATURES_WITH_PLAN,
    FEATURES_WITHOUT_LOAD,
    FEATURES_WITHOUT_PLAN,
)
from ett_forecast.lightgbm_model import LightGBMForecaster

REPORTED_HORIZONS = [1, 3, 6, 12, 24]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="基準の予測と LightGBM を後半 1 年のローリング検証で評価する"
    )
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    for transformer in TRANSFORMERS:
        frame = mask_unreliable_values(load_hourly(args.data_dir / f"ETTh{transformer}.csv"))
        folds = monthly_folds(pd.DatetimeIndex(frame.index))
        points: dict[str, Forecaster] = {
            "persistence": Persistence(),
            "previous_day": PreviousDay(),
            "persistence_hourly": PersistenceWithHourlyMargin(MEDIAN),
            "lightgbm_without_load": LightGBMForecaster(FEATURES_WITHOUT_LOAD),
            "lightgbm_without_plan": LightGBMForecaster(FEATURES_WITHOUT_PLAN),
            "lightgbm_with_plan": LightGBMForecaster(FEATURES_WITH_PLAN),
        }
        uppers: dict[str, Forecaster] = {
            "persistence_upper": CoverageCalibrated(
                PersistenceWithMargin(UPPER_BOUND_COVERAGE), UPPER_BOUND_COVERAGE
            ),
            "persistence_hourly_upper": CoverageCalibrated(
                PersistenceWithHourlyMargin(UPPER_BOUND_COVERAGE), UPPER_BOUND_COVERAGE
            ),
            "lightgbm_upper": CoverageCalibrated(
                LightGBMForecaster(FEATURES_WITH_PLAN, quantile=UPPER_BOUND_COVERAGE),
                UPPER_BOUND_COVERAGE,
            ),
        }
        point_results = backtest(frame, points, folds)
        upper_results = backtest(frame, uppers, folds)
        if args.output_dir is not None:
            args.output_dir.mkdir(parents=True, exist_ok=True)
            point_results.to_csv(args.output_dir / f"point_ETTh{transformer}.csv", index=False)
            upper_results.to_csv(args.output_dir / f"upper_ETTh{transformer}.csv", index=False)

        threshold = high_temperature_threshold(frame)
        high = point_results[point_results["actual"] >= threshold]
        print(f"Transformer {transformer}: MAE [degC]")
        print(
            mae_by_horizon(point_results, list(points)).loc[REPORTED_HORIZONS].round(2).to_string()
        )
        scored = high.dropna(subset=["actual", *points]).groupby("horizon").size().rename("count")
        print(f"Transformer {transformer}: MAE [degC] where actual >= {threshold:.1f}")
        print(
            mae_by_horizon(high, list(points))
            .round(2)
            .join(scored)
            .loc[REPORTED_HORIZONS]
            .to_string()
        )
        print(f"Transformer {transformer}: {UPPER_BOUND_COVERAGE:.0%} upper bound")
        summary = upper_bound_summary(upper_results, list(uppers)).loc[REPORTED_HORIZONS]
        print(summary.round(3).to_string())


if __name__ == "__main__":
    main()
