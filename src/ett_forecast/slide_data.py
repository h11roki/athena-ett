import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ett_forecast.cleaning import filled_days, mask_unreliable_values
from ett_forecast.dataset import HOURS_PER_DAY, TARGET_COLUMN, load_hourly
from ett_forecast.evaluation import (
    high_temperature_threshold,
    mae_by_horizon,
    margin_at_coverage,
    upper_bound_summary,
    weekly_bootstrap_interval,
)

TRANSFORMERS = (1, 2)
POINT_METHODS = [
    "persistence",
    "previous_day",
    "lightgbm_without_load",
    "lightgbm_without_plan",
    "lightgbm_with_plan",
]
UPPER_METHODS = ["persistence_upper", "persistence_hourly_upper", "lightgbm_upper"]
PROFILE_COLUMNS = [TARGET_COLUMN, "HUFL"]
AFTERNOON = (12, 17)
COVERAGE = 0.95
STRICTER_COVERAGE = 0.99
DIGITS = 6
QUARTER_HOUR_WINDOWS = {
    "glitch": (2, "2017-05-10 11:00", "2017-05-10 15:00"),
    "dip": (1, "2016-07-14 16:00", "2016-07-14 20:00"),
}
CITED = {
    "strongest_anomaly_correlation": {"value": -0.12, "source": "notebooks/01_eda.ipynb 7 節"},
    "winter_bias_with_absolute_levels": {"value": 1.65, "source": "ADR 0008"},
    "one_hour_mae_by_design": {"pooled": 1.13, "per_horizon": 0.41, "source": "ADR 0010"},
}


def by_horizon(table: pd.DataFrame) -> dict[str, list[float]]:
    return {str(column): table[column].round(DIGITS).tolist() for column in table.columns}


def dataset_summary(raw: pd.DataFrame, masked: pd.DataFrame) -> dict[str, object]:
    hour = pd.DatetimeIndex(masked.index).hour
    profile = masked[PROFILE_COLUMNS].groupby(hour).mean()
    standardized = (profile - profile.mean()) / profile.std()
    monthly = masked[TARGET_COLUMN].resample("MS").mean()
    apparent_power = pd.Series(np.hypot(masked["HUFL"], masked["HULL"]), index=masked.index)
    filled_hours = int(filled_days(raw).sum())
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
        "mean_apparent_power": {
            "first_year": round(float(apparent_power["2016-07":"2017-06"].mean()), 1),
            "second_year": round(float(apparent_power["2017-07":"2018-06"].mean()), 1),
        },
    }


def point_summary(points: pd.DataFrame, high_temperature: float) -> dict[str, object]:
    scored = points.dropna(subset=["actual", *POINT_METHODS])
    errors = scored[POINT_METHODS].sub(scored["actual"], axis=0).abs()
    plan_effect = errors["lightgbm_with_plan"] - errors["lightgbm_without_plan"]
    load_effect = errors["lightgbm_with_plan"] - errors["lightgbm_without_load"]
    hot = scored[scored["actual"] >= high_temperature]
    return {
        "mae": by_horizon(mae_by_horizon(scored, POINT_METHODS)),
        "plan_effect_interval": by_horizon(weekly_bootstrap_interval(plan_effect, scored)),
        "load_effect_interval": by_horizon(weekly_bootstrap_interval(load_effect, scored)),
        "high_temperature": {
            "threshold": round(high_temperature, 1),
            "scored_hours": int(hot.groupby("horizon").size().min()),
            "mae": by_horizon(mae_by_horizon(hot, POINT_METHODS)),
        },
    }


def upper_summary(uppers: pd.DataFrame) -> dict[str, object]:
    scored = uppers.dropna(subset=["actual", *UPPER_METHODS])
    summary = upper_bound_summary(scored, UPPER_METHODS)
    margin = pd.DataFrame(summary.xs("margin", axis=1, level=0))
    coverage = pd.DataFrame(summary.xs("coverage", axis=1, level=0))
    saving = scored["lightgbm_upper"] - scored["persistence_hourly_upper"]
    in_afternoon = scored["target_time"].dt.hour.between(*AFTERNOON)
    afternoon = scored[in_afternoon]
    afternoon_summary = upper_bound_summary(afternoon, UPPER_METHODS)
    other_summary = upper_bound_summary(scored[~in_afternoon], UPPER_METHODS)
    switched = scored["lightgbm_upper"].where(~in_afternoon, scored["persistence_hourly_upper"])
    switched_summary = upper_bound_summary(scored.assign(switched=switched), ["switched"])
    return {
        "upper_margin": by_horizon(margin),
        "upper_coverage": by_horizon(coverage),
        "margin_difference_interval": by_horizon(weekly_bootstrap_interval(saving, scored)),
        "margin_at_stricter_coverage": by_horizon(
            margin_at_coverage(scored, UPPER_METHODS, STRICTER_COVERAGE)
        ),
        "afternoon": {
            "upper_coverage": by_horizon(
                pd.DataFrame(afternoon_summary.xs("coverage", axis=1, level=0))
            ),
            "margin_at_same_coverage": by_horizon(
                margin_at_coverage(afternoon, UPPER_METHODS, COVERAGE)
            ),
        },
        "outside_afternoon_coverage": by_horizon(
            pd.DataFrame(other_summary.xs("coverage", axis=1, level=0))
        ),
        "hourly_rule_in_afternoon_margin": switched_summary["margin", "switched"]
        .round(DIGITS)
        .tolist(),
    }


def transformer_summary(
    raw: pd.DataFrame, results_dir: Path, transformer: int
) -> dict[str, object]:
    masked = mask_unreliable_values(raw)
    times = ["origin", "target_time"]
    points = pd.read_csv(results_dir / f"point_ETTh{transformer}.csv", parse_dates=times)
    uppers = pd.read_csv(results_dir / f"upper_ETTh{transformer}.csv", parse_dates=times)
    return {
        **dataset_summary(raw, masked),
        **point_summary(points, high_temperature_threshold(masked)),
        **upper_summary(uppers),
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
