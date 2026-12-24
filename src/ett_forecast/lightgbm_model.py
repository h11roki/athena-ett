from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor

import lightgbm as lgb
import pandas as pd

from ett_forecast.dataset import HORIZONS
from ett_forecast.features import CURRENT_TARGET, LOOKBACK_HOURS, TARGET_CHANGE, build_rows
from ett_forecast.quantiles import validated_quantile

NUM_BOOST_ROUND = 300
LEARNING_RATE = 0.05
NUM_LEAVES = 31
MIN_DATA_IN_LEAF = 50


class LightGBMForecaster:
    def __init__(self, feature_columns: Sequence[str], quantile: float = 0.5) -> None:
        self.feature_columns = list(feature_columns)
        self.quantile = validated_quantile(quantile)
        self.models: dict[int, lgb.Booster] = {}

    def fit(self, history: pd.DataFrame) -> None:
        with ThreadPoolExecutor() as executor:
            boosters = executor.map(lambda horizon: self._train(history, horizon), HORIZONS)
            self.models = dict(zip(HORIZONS, boosters, strict=True))

    def predict(
        self, frame: pd.DataFrame, origins: pd.DatetimeIndex, horizons: tuple[int, ...]
    ) -> pd.DataFrame:
        if not self.models:
            raise RuntimeError("predict の前に fit を呼ぶ")
        if not set(horizons) <= set(self.models):
            raise ValueError(f"fit で学習していない予測の範囲がある: {horizons}")
        if origins.empty:
            return pd.DataFrame(index=origins, columns=list(horizons), dtype=float)
        window = frame.loc[
            origins.min() - pd.Timedelta(hours=LOOKBACK_HOURS) : origins.max()
            + pd.Timedelta(hours=max(horizons))
        ]
        return pd.DataFrame(
            {horizon: self._predict_horizon(window, origins, horizon) for horizon in horizons},
            index=origins,
        )

    def _train(self, history: pd.DataFrame, horizon: int) -> lgb.Booster:
        rows = build_rows(history, horizon)
        usable = rows[rows[TARGET_CHANGE].notna() & rows[CURRENT_TARGET].notna()]
        parameters = {
            "objective": "quantile",
            "alpha": self.quantile,
            "learning_rate": LEARNING_RATE,
            "num_leaves": NUM_LEAVES,
            "min_data_in_leaf": MIN_DATA_IN_LEAF,
            "num_threads": 1,
            "verbosity": -1,
        }
        dataset = lgb.Dataset(usable[self.feature_columns], usable[TARGET_CHANGE])
        return lgb.train(parameters, dataset, num_boost_round=NUM_BOOST_ROUND)

    def _predict_horizon(
        self, window: pd.DataFrame, origins: pd.DatetimeIndex, horizon: int
    ) -> pd.Series:
        rows = build_rows(window, horizon).reindex(origins)
        return rows[CURRENT_TARGET] + self.models[horizon].predict(rows[self.feature_columns])
