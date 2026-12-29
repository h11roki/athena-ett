import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from ett_forecast.cleaning import filled_days, mask_unreliable_values
from ett_forecast.dataset import HOURS_PER_DAY, TARGET_COLUMN, TRANSFORMERS, load_hourly
from ett_forecast.evaluation import (
    UPPER_BOUND_COVERAGE,
    high_temperature_threshold,
    mae_by_horizon,
    margin_at_coverage,
    upper_bound_summary,
    weekly_bootstrap_interval,
    weekly_bootstrap_margin_interval,
)
from ett_forecast.features import FEATURES_WITH_PLAN, FEATURES_WITHOUT_LOAD

POINT_BASELINES = ["persistence", "previous_day", "persistence_hourly"]
POINT_METHODS = [
    *POINT_BASELINES,
    "lightgbm_without_load",
    "lightgbm_without_plan",
    "lightgbm_with_plan",
]
HOURLY_RULE = "persistence_hourly_upper"
FORECAST = "lightgbm_upper"
UPPER_METHODS = ["persistence_upper", HOURLY_RULE, FORECAST]
PROFILE_COLUMNS = [TARGET_COLUMN, "HUFL"]
MORNING = (9, 11)
AFTERNOON = (12, 17)
SUMMER_MONTHS = (7, 9)
MONTHLY_COVERAGE_HORIZONS = [6, 12]
STRICTER_COVERAGE = 0.99
DIGITS = 6
QUARTER_HOUR_WINDOWS = {
    "glitch": (2, "2017-05-10 11:00", "2017-05-10 15:00"),
    "dip": (1, "2016-07-14 16:00", "2016-07-14 20:00"),
}
CITED = {
    "strongest_anomaly_correlation": {
        "active_power": -0.12,
        "apparent_power": 0.17,
        "source": "notebooks/01_eda.ipynb 7 節",
    },
    "winter_bias_with_absolute_levels": {"value": 1.65, "source": "ADR 0008"},
    "one_hour_mae_by_design": {
        "persistence": 0.94,
        "pooled": 1.12,
        "per_horizon": 0.40,
        "source": "ADR 0010",
    },
}


def by_horizon(table: pd.DataFrame) -> dict[str, list[float]]:
    return {str(column): table[column].round(DIGITS).tolist() for column in table.columns}


def dataset_summary(raw: pd.DataFrame, masked: pd.DataFrame) -> dict[str, object]:
    hour = pd.DatetimeIndex(masked.index).hour
    profile = masked[PROFILE_COLUMNS].groupby(hour).mean()
    standardized = (profile - profile.mean()) / profile.std()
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
        "monthly_target": monthly_means_by_year(masked[TARGET_COLUMN]),
        "monthly_apparent_power": monthly_means_by_year(apparent_power),
    }


def monthly_means_by_year(values: pd.Series) -> dict[str, list[float]]:
    monthly = values.resample("MS").mean().round(2)
    return {
        "first_year": monthly["2016-07":"2017-06"].tolist(),
        "second_year": monthly["2017-07":"2018-06"].tolist(),
    }


def point_summary(points: pd.DataFrame, high_temperature: float) -> dict[str, object]:
    scored = points.dropna(subset=["actual", *POINT_METHODS])
    errors = scored[POINT_METHODS].sub(scored["actual"], axis=0).abs()
    load_effect = errors["lightgbm_with_plan"] - errors["lightgbm_without_load"]
    hot = scored[scored["actual"] >= high_temperature]
    return {
        "mae": by_horizon(mae_by_horizon(scored, POINT_METHODS)),
        "baseline_difference_interval": {
            baseline: by_horizon(
                weekly_bootstrap_interval(errors["lightgbm_with_plan"] - errors[baseline], scored)
            )
            for baseline in POINT_BASELINES
        },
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
    difference = scored[FORECAST] - scored[HOURLY_RULE]
    hour = scored["target_time"].dt.hour
    in_afternoon = hour.between(*AFTERNOON)
    switched = scored[FORECAST].where(~in_afternoon, scored[HOURLY_RULE])
    switched_margin = (switched - scored["actual"]).groupby(scored["horizon"]).mean()
    switched_coverage = switched.ge(scored["actual"]).groupby(scored["horizon"]).mean()
    switched_difference = switched - scored[HOURLY_RULE]
    return {
        "upper_margin": by_horizon(pd.DataFrame(summary["margin"])),
        "upper_coverage": by_horizon(pd.DataFrame(summary["coverage"])),
        "margin_difference_interval": by_horizon(weekly_bootstrap_interval(difference, scored)),
        "margin_at_stricter_coverage": by_horizon(
            margin_at_coverage(scored, UPPER_METHODS, STRICTER_COVERAGE)
        ),
        "afternoon": afternoon_summary(scored[in_afternoon]),
        "morning_coverage": coverage_by_horizon(scored[hour.between(*MORNING)]),
        "hourly_rule_in_afternoon_margin": switched_margin.round(DIGITS).tolist(),
        "hourly_rule_in_afternoon_coverage": switched_coverage.round(DIGITS).tolist(),
        "hourly_rule_in_afternoon_difference_interval": by_horizon(
            weekly_bootstrap_interval(switched_difference, scored)
        ),
    }


def coverage_by_horizon(results: pd.DataFrame) -> dict[str, list[float]]:
    return by_horizon(pd.DataFrame(upper_bound_summary(results, UPPER_METHODS)["coverage"]))


def afternoon_summary(afternoon: pd.DataFrame) -> dict[str, object]:
    covered = afternoon[UPPER_METHODS].ge(afternoon["actual"], axis=0).astype(float)
    in_summer = pd.to_datetime(afternoon["month"]).dt.month.between(*SUMMER_MONTHS)
    return {
        "upper_coverage": coverage_by_horizon(afternoon),
        "summer_coverage": coverage_by_horizon(afternoon[in_summer]),
        "monthly_coverage": {
            str(horizon): by_horizon(
                covered[afternoon["horizon"] == horizon].groupby(afternoon["month"]).mean()
            )
            for horizon in MONTHLY_COVERAGE_HORIZONS
        },
        "margin_at_same_coverage": by_horizon(
            margin_at_coverage(afternoon, UPPER_METHODS, UPPER_BOUND_COVERAGE)
        ),
        "margin_difference_interval": by_horizon(
            weekly_bootstrap_margin_interval(afternoon, HOURLY_RULE, FORECAST, UPPER_BOUND_COVERAGE)
        ),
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
        "feature_counts": {
            "without_load": len(FEATURES_WITHOUT_LOAD),
            "with_plan": len(FEATURES_WITH_PLAN),
        },
        "cited": CITED,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(deck, ensure_ascii=False, indent=1, allow_nan=False))


if __name__ == "__main__":
    main()
