"""기술적 지표 (pandas Series 입력)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def true_range(df: pd.DataFrame) -> pd.Series:
    prev = df["Close"].shift(1)
    return pd.concat([df["High"] - df["Low"], (df["High"] - prev).abs(), (df["Low"] - prev).abs()], axis=1).max(axis=1)


def atr(df: pd.DataFrame, n: int = 20) -> pd.Series:
    return true_range(df).rolling(n, min_periods=n).mean()


def rsi(s: pd.Series, n: int = 2) -> pd.Series:
    d = s.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = up / dn.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    return out.where(dn != 0, 100.0)


def realized_vol(s: pd.Series, n: int = 20) -> pd.Series:
    """연환산 실현변동성(%)."""
    return np.log(s).diff().rolling(n, min_periods=n).std() * np.sqrt(252) * 100


def drawdown_from_high(s: pd.Series, n: int = 60) -> pd.Series:
    """n일 최고 종가 대비 현재 하락률(%, 양수)."""
    return (1 - s / s.rolling(n, min_periods=1).max()) * 100
