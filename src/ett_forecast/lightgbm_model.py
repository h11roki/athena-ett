from collections.abc import Sequence

import lightgbm as lgb
import pandas as pd

from ett_forecast.dataset import HORIZONS
from ett_forecast.features import CURRENT_TARGET, LOOKBACK_HOURS, TARGET_CHANGE, build_rows

NUM_BOOST_ROUND = 300
LEARNING_RATE = 0.05
NUM_LEAVES = 31
MIN_DATA_IN_LEAF = 50


class LightGBMForecaster:
    def __init__(self, feature_columns: Sequence[str], quantile: float = 0.5) -> None:
        if not 0 < quantile < 1:
            raise ValueError(f"分位点は 0 と 1 の間でなければならない: {quantile}")
        self.feature_columns = list(feature_columns)
        self.quantile = quantile
        self.model: lgb.Booster | None = None

    def fit(self, history: pd.DataFrame) -> None:
        rows = build_rows(history, HORIZONS)
        usable = rows[rows[TARGET_CHANGE].notna() & rows[CURRENT_TARGET].notna()]
        parameters = {
            "objective": "quantile",
            "alpha": self.quantile,
            "learning_rate": LEARNING_RATE,
            "num_leaves": NUM_LEAVES,
            "min_data_in_leaf": MIN_DATA_IN_LEAF,
            "verbosity": -1,
        }
        dataset = lgb.Dataset(usable[self.feature_columns], usable[TARGET_CHANGE])
        self.model = lgb.train(parameters, dataset, num_boost_round=NUM_BOOST_ROUND)

    def predict(
        self, frame: pd.DataFrame, origins: pd.DatetimeIndex, horizons: tuple[int, ...]
    ) -> pd.DataFrame:
        if self.model is None:
            raise RuntimeError("predict の前に fit を呼ぶ")
        if origins.empty:
            return pd.DataFrame(index=origins, columns=list(horizons), dtype=float)
        window = frame.loc[
            origins.min() - pd.Timedelta(hours=LOOKBACK_HOURS) : origins.max()
            + pd.Timedelta(hours=max(horizons))
        ]
        rows = build_rows(window, horizons)
        rows = rows[rows.index.isin(origins)]
        forecast = rows[CURRENT_TARGET].to_numpy() + self.model.predict(rows[self.feature_columns])
        long = pd.Series(forecast, index=pd.MultiIndex.from_arrays([rows.index, rows["horizon"]]))
        return long.unstack("horizon").reindex(index=origins, columns=list(horizons))
