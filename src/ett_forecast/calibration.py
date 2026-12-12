import pandas as pd

from ett_forecast.dataset import HORIZONS, TARGET_COLUMN
from ett_forecast.evaluation import Forecaster

CALIBRATION_DAYS = 60


class CoverageCalibrated:
    def __init__(self, upper_bound: Forecaster, coverage: float) -> None:
        if not 0 < coverage < 1:
            raise ValueError(f"被覆率は 0 と 1 の間でなければならない: {coverage}")
        self.upper_bound = upper_bound
        self.coverage = coverage
        self.offsets: dict[int, float] = {}

    def fit(self, history: pd.DataFrame) -> None:
        calibration_start = history.index.max() - pd.Timedelta(days=CALIBRATION_DAYS)
        calibration_origins = pd.DatetimeIndex(history.index[history.index > calibration_start])
        self.upper_bound.fit(history[history.index <= calibration_start])
        bounds = self.upper_bound.predict(history, calibration_origins, HORIZONS)
        target = history[TARGET_COLUMN]
        self.offsets = {}
        for horizon in HORIZONS:
            actual = target.reindex(calibration_origins + pd.Timedelta(hours=horizon)).to_numpy()
            shortfall = pd.Series(actual - bounds[horizon].to_numpy()).dropna()
            if shortfall.empty:
                raise ValueError(f"{horizon} 時間先の補正に使える実測が無い")
            self.offsets[horizon] = float(shortfall.quantile(self.coverage))

    def predict(
        self, frame: pd.DataFrame, origins: pd.DatetimeIndex, horizons: tuple[int, ...]
    ) -> pd.DataFrame:
        bounds = self.upper_bound.predict(frame, origins, horizons)
        return bounds + pd.Series({horizon: self.offsets[horizon] for horizon in horizons})
