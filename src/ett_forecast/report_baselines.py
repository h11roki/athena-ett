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

TRANSFORMERS = (1, 2)
REPORTED_HORIZONS = [1, 3, 6, 12, 24]
FORECASTERS: dict[str, Forecaster] = {"persistence": Persistence(), "previous_day": PreviousDay()}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="基準の予測を後半 1 年のローリング検証で評価する")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    args = parser.parse_args(argv)

    methods = list(FORECASTERS)
    for transformer in TRANSFORMERS:
        frame = mask_unreliable_values(load_hourly(args.data_dir / f"ETTh{transformer}.csv"))
        results = backtest(frame, FORECASTERS, monthly_folds(pd.DatetimeIndex(frame.index)))
        threshold = high_temperature_threshold(frame)
        table = pd.concat(
            {
                "all": mae_by_horizon(results, methods),
                f"actual >= {threshold:.1f}": mae_by_horizon(
                    results[results["actual"] >= threshold], methods
                ),
            },
            axis=1,
        )
        print(f"Transformer {transformer}: MAE [degC]")
        print(table.loc[REPORTED_HORIZONS].round(2).to_string())


if __name__ == "__main__":
    main()
