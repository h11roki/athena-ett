import pandas as pd
import pytest

from ett_forecast.slide_data import monthly_means_by_year, point_summary, upper_summary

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
    afternoon = upper_summary(upper_results_short_only_in_the_afternoon())["afternoon"]

    assert isinstance(afternoon, dict)
    assert afternoon["upper_coverage"] == {
        "persistence_upper": [1.0],
        "persistence_hourly_upper": [1.0],
        "lightgbm_upper": [0.0],
    }


def test_switched_margin_uses_the_hourly_rule_only_in_the_afternoon() -> None:
    summary = upper_summary(upper_results_short_only_in_the_afternoon())

    assert summary["hourly_rule_in_afternoon_margin"] == [0.25 * 4.0 + 0.75 * 2.0]


def test_switched_coverage_uses_the_hourly_rule_only_in_the_afternoon() -> None:
    results = upper_results_short_only_in_the_afternoon()
    morning = results["target_time"].dt.hour < 6
    results = results.assign(lightgbm_upper=results["lightgbm_upper"].mask(morning, 19.0))

    assert upper_summary(results)["hourly_rule_in_afternoon_coverage"] == [0.75]


def test_summer_coverage_covers_the_afternoons_of_july_to_september_only() -> None:
    july = upper_results_short_only_in_the_afternoon()
    covered_months = [
        july.assign(month=month, lightgbm_upper=30.0) for month in ["2017-09", "2017-10", "2018-06"]
    ]
    results = pd.concat([july, *covered_months], ignore_index=True)

    afternoon = upper_summary(results)["afternoon"]

    assert isinstance(afternoon, dict)
    assert afternoon["upper_coverage"]["lightgbm_upper"] == [0.75]
    assert afternoon["summer_coverage"]["lightgbm_upper"] == [0.5]


def test_switched_difference_is_zero_in_the_afternoon_and_forecast_minus_rule_elsewhere() -> None:
    summary = upper_summary(upper_results_short_only_in_the_afternoon())

    interval = summary["hourly_rule_in_afternoon_difference_interval"]

    assert interval == {"low": [0.75 * -2.0], "high": [0.75 * -2.0]}


def test_morning_coverage_covers_nine_to_eleven_only() -> None:
    results = three_weeks_of_results()
    hour = results["target_time"].dt.hour
    results = results.assign(
        persistence_upper=30.0,
        persistence_hourly_upper=pd.Series(19.0, index=results.index).mask(
            hour.between(9, 11), 21.0
        ),
        lightgbm_upper=pd.Series(21.0, index=results.index).mask(hour == 11, 19.0),
    )

    coverage = upper_summary(results)["morning_coverage"]

    assert coverage == {
        "persistence_upper": [1.0],
        "persistence_hourly_upper": [1.0],
        "lightgbm_upper": [pytest.approx(2 / 3, abs=1e-6)],
    }


def test_afternoon_summary_compares_methods_at_the_same_coverage_in_the_afternoon() -> None:
    results = three_weeks_of_results()
    hour = results["target_time"].dt.hour
    one_hour_a_week = (results["target_time"].dt.day_of_week == 1) & (hour == 13)
    error = pd.Series(1.0, index=results.index).mask(hour == 12, -1.0).mask(one_hour_a_week, -5.0)
    error = error.where(hour.between(12, 17), 100.0)
    short = results.assign(
        persistence_upper=30.0,
        persistence_hourly_upper=20.0 + 3 * error,
        lightgbm_upper=20.0 + error,
    )
    longer_horizon = short.assign(
        horizon=2 * HORIZON, persistence_hourly_upper=30.0, lightgbm_upper=30.0
    )

    afternoon = upper_summary(pd.concat([short, longer_horizon], ignore_index=True))["afternoon"]

    assert isinstance(afternoon, dict)
    assert afternoon["monthly_coverage"]["6"]["lightgbm_upper"] == [
        pytest.approx(34 / 42, abs=1e-6)
    ]
    assert afternoon["monthly_coverage"]["12"]["lightgbm_upper"] == [1.0]
    assert afternoon["margin_at_same_coverage"]["lightgbm_upper"][0] == pytest.approx(
        32 / 21, abs=1e-6
    )
    interval = afternoon["margin_difference_interval"]
    assert interval["low"][0] == pytest.approx(-64 / 21, abs=1e-6)
    assert interval["high"][0] == pytest.approx(-64 / 21, abs=1e-6)


def test_margin_difference_is_forecast_minus_hourly_rule() -> None:
    results = upper_results_short_only_in_the_afternoon().assign(lightgbm_upper=22.0)

    assert upper_summary(results)["margin_difference_interval"] == {"low": [-2.0], "high": [-2.0]}


def test_mae_differences_are_model_with_plan_minus_the_compared_method() -> None:
    results = three_weeks_of_results().assign(
        persistence=23.0,
        previous_day=16.0,
        persistence_hourly=22.5,
        lightgbm_without_load=20.5,
        lightgbm_without_plan=21.5,
        lightgbm_with_plan=21.0,
    )

    summary = point_summary(results, high_temperature=20.0)

    assert summary["baseline_difference_interval"] == {
        "persistence": {"low": [-2.0], "high": [-2.0]},
        "previous_day": {"low": [-3.0], "high": [-3.0]},
        "persistence_hourly": {"low": [-1.5], "high": [-1.5]},
    }
    assert summary["load_effect_interval"] == {"low": [0.5], "high": [0.5]}


def test_monthly_means_are_split_into_the_two_years_from_july_to_june() -> None:
    hours = pd.date_range("2016-07-01", "2018-06-30 23:00", freq="h")
    months_since_start = (hours.year - 2016) * 12 + hours.month - 7
    values = pd.Series(months_since_start.astype(float), index=hours)

    means = monthly_means_by_year(values)

    assert means == {
        "first_year": [float(month) for month in range(12)],
        "second_year": [float(month) for month in range(12, 24)],
    }
