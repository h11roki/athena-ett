import argparse
from pathlib import Path

import pandas as pd

from ett_forecast.baselines import Persistence, PreviousDay
from ett_forecast.cleaning import mask_unreliable_values
from ett_forecast.dataset import load_hourly
from ett_forecast.evaluation import (
    Forecaster,
    backtest,
    high_temperature_threshold,
    mae_by_horizon,
    monthly_folds,
)
from ett_forecast.features import FEATURES_WITH_PLAN, FEATURES_WITHOUT_PLAN
from ett_forecast.lightgbm_model import LightGBMForecaster

TRANSFORMERS = (1, 2)
REPORTED_HORIZONS = [1, 3, 6, 12, 24]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="基準の予測と LightGBM を後半 1 年のローリング検証で評価する"
    )
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args(argv)

    forecasters: dict[str, Forecaster] = {
        "persistence": Persistence(),
        "previous_day": PreviousDay(),
        "lightgbm_without_plan": LightGBMForecaster(FEATURES_WITHOUT_PLAN),
        "lightgbm_with_plan": LightGBMForecaster(FEATURES_WITH_PLAN),
    }
    methods = list(forecasters)
    for transformer in TRANSFORMERS:
        frame = mask_unreliable_values(load_hourly(args.data_dir / f"ETTh{transformer}.csv"))
        results = backtest(frame, forecasters, monthly_folds(pd.DatetimeIndex(frame.index)))
        if args.output_dir is not None:
            args.output_dir.mkdir(parents=True, exist_ok=True)
            results.to_csv(args.output_dir / f"backtest_ETTh{transformer}.csv", index=False)
        threshold = high_temperature_threshold(frame)
        print(f"Transformer {transformer}: MAE [degC]")
        print(mae_by_horizon(results, methods).loc[REPORTED_HORIZONS].round(2).to_string())
        print(f"Transformer {transformer}: MAE [degC] where actual >= {threshold:.1f}")
        high = results[results["actual"] >= threshold]
        print(mae_by_horizon(high, methods).loc[REPORTED_HORIZONS].round(2).to_string())


if __name__ == "__main__":
    main()
