import argparse
import json
from pathlib import Path

import pandas as pd

from ett_forecast.cleaning import filled_days, mask_unreliable_values
from ett_forecast.dataset import HOURS_PER_DAY, TARGET_COLUMN, load_hourly
from ett_forecast.evaluation import mae_by_horizon, upper_bound_summary

TRANSFORMERS = (1, 2)
POINT_METHODS = ["persistence", "previous_day", "lightgbm_without_plan", "lightgbm_with_plan"]
UPPER_METHODS = ["persistence_upper", "persistence_hourly_upper", "lightgbm_upper"]
PROFILE_COLUMNS = [TARGET_COLUMN, "HUFL"]
QUARTER_HOUR_WINDOWS = {
    "glitch": (2, "2017-05-10 11:00", "2017-05-10 15:00"),
    "dip": (1, "2016-07-14 16:00", "2016-07-14 20:00"),
}
CITED = {
    "max_anomaly_correlation": {"value": 0.12, "source": "notebooks/01_eda.ipynb 7 節"},
    "winter_bias_with_absolute_levels": {"value": 1.65, "source": "ADR 0008"},
}


def transformer_summary(
    raw: pd.DataFrame, results_dir: Path, transformer: int
) -> dict[str, object]:
    masked = mask_unreliable_values(raw)
    hour = pd.DatetimeIndex(masked.index).hour
    profile = masked[PROFILE_COLUMNS].groupby(hour).mean()
    standardized = (profile - profile.mean()) / profile.std()
    monthly = masked[TARGET_COLUMN].resample("MS").mean()
    filled_hours = int(filled_days(raw).sum())

    points = pd.read_csv(results_dir / f"point_ETTh{transformer}.csv")
    uppers = pd.read_csv(results_dir / f"upper_ETTh{transformer}.csv")
    upper = upper_bound_summary(uppers, UPPER_METHODS)
    margin = pd.DataFrame(upper.xs("margin", axis=1, level=0))
    coverage = pd.DataFrame(upper.xs("coverage", axis=1, level=0))
    return {
        "masked_target_hours": int(masked[TARGET_COLUMN].isna().sum()),
        "hours": len(masked),
        "filled_hours": filled_hours,
        "filled_days": filled_hours // HOURS_PER_DAY,
        "hourly_profile": {
            column: standardized[column].round(3).tolist() for column in PROFILE_COLUMNS
        },
        "peak_hour": {
            column: int(profile[column].to_numpy().argmax()) for column in PROFILE_COLUMNS
        },
        "monthly_target": {
            "first_year": monthly["2016-07":"2017-06"].round(2).tolist(),
            "second_year": monthly["2017-07":"2018-06"].round(2).tolist(),
        },
        "mae": mae_by_horizon(points, POINT_METHODS).round(3).to_dict(orient="list"),
        "upper_margin": margin.round(3).to_dict(orient="list"),
        "upper_mean_coverage": coverage.mean().round(4).to_dict(),
    }


def quarter_hour_window(
    data_dir: Path, transformer: int, start: str, end: str
) -> dict[str, object]:
    frame = pd.read_csv(data_dir / f"ETTm{transformer}.csv", parse_dates=["date"], index_col="date")
    window = frame.loc[start:end, TARGET_COLUMN]
    return {
        "transformer": transformer,
        "date": pd.Timestamp(start).strftime("%Y-%m-%d"),
        "labels": pd.DatetimeIndex(window.index).strftime("%H:%M").tolist(),
        "values": window.round(2).tolist(),
    }


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="報告スライドに使う数字を JSON にまとめる")
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--results-dir", type=Path, default=Path("results"))
    parser.add_argument("--output", type=Path, default=Path("slides/deck_data.json"))
    args = parser.parse_args(argv)

    deck = {
        "transformers": {
            str(transformer): transformer_summary(
                load_hourly(args.data_dir / f"ETTh{transformer}.csv"), args.results_dir, transformer
            )
            for transformer in TRANSFORMERS
        },
        "quarter_hour_windows": {
            name: quarter_hour_window(args.data_dir, transformer, start, end)
            for name, (transformer, start, end) in QUARTER_HOUR_WINDOWS.items()
        },
        "cited": CITED,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(deck, ensure_ascii=False, indent=1, allow_nan=False))


if __name__ == "__main__":
    main()
