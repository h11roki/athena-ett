import pandas as pd

from ett_forecast.slide_data import point_summary, upper_summary

HORIZON = 6


def three_weeks_of_results() -> pd.DataFrame:
    origin = pd.date_range("2017-07-03 00:00", periods=3 * 7 * 24, freq="h")
    return pd.DataFrame(
        {
            "month": origin.strftime("%Y-%m"),
            "origin": origin,
            "horizon": HORIZON,
            "target_time": origin + pd.Timedelta(hours=HORIZON),
            "actual": 20.0,
        }
    )


def upper_results_short_only_in_the_afternoon() -> pd.DataFrame:
    results = three_weeks_of_results()
    afternoon = results["target_time"].dt.hour.between(12, 17)
    results["persistence_upper"] = 30.0
    results["persistence_hourly_upper"] = 24.0
    results["lightgbm_upper"] = 22.0
    return results.assign(lightgbm_upper=results["lightgbm_upper"].mask(afternoon, 19.0))


def test_afternoon_is_the_hour_being_forecast_not_the_origin_hour() -> None:
    summary = upper_summary(upper_results_short_only_in_the_afternoon())

    assert summary["outside_afternoon_coverage"] == {
        "persistence_upper": [1.0],
        "persistence_hourly_upper": [1.0],
        "lightgbm_upper": [1.0],
    }


def test_switched_margin_uses_the_hourly_rule_only_in_the_afternoon() -> None:
    summary = upper_summary(upper_results_short_only_in_the_afternoon())

    assert summary["hourly_rule_in_afternoon_margin"] == [0.25 * 4.0 + 0.75 * 2.0]


def test_margin_difference_is_forecast_minus_hourly_rule() -> None:
    results = upper_results_short_only_in_the_afternoon().assign(lightgbm_upper=22.0)

    assert upper_summary(results)["margin_difference_interval"] == {"low": [-2.0], "high": [-2.0]}


def test_mae_differences_are_model_with_plan_minus_the_compared_method() -> None:
    results = three_weeks_of_results().assign(
        persistence=23.0,
        previous_day=16.0,
        lightgbm_without_load=20.5,
        lightgbm_without_plan=21.5,
        lightgbm_with_plan=21.0,
    )

    summary = point_summary(results, high_temperature=20.0)

    assert summary["baseline_difference_interval"] == {
        "persistence": {"low": [-2.0], "high": [-2.0]},
        "previous_day": {"low": [-3.0], "high": [-3.0]},
    }
    assert summary["load_effect_interval"] == {"low": [0.5], "high": [0.5]}
