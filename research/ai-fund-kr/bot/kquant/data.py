"""과거 일봉 데이터: FinanceDataReader → pykrx 순서로 시도하고 CSV로 캐시한다.
데이터를 만들어 내지 않는다. 받을 수 없으면 예외를 던진다(synthetic은 테스트·데모 전용)."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

COLS = ["Open", "High", "Low", "Close", "Volume"]


class DataError(RuntimeError):
    pass


def _norm(df: pd.DataFrame) -> pd.DataFrame:
    ren = {"시가": "Open", "고가": "High", "저가": "Low", "종가": "Close", "거래량": "Volume"}
    df = df.rename(columns=ren)
    df.index = pd.to_datetime(df.index)
    df = df[COLS].astype(float)
    return df[df["Close"] > 0].sort_index()


def load_daily(ticker: str, start: str, end: str | None = None, cache_dir: str | None = None,
               max_cache_age_h: float = 12) -> pd.DataFrame:
    end = end or date.today().isoformat()
    cache = Path(cache_dir) / f"{ticker}.csv" if cache_dir else None
    if cache and cache.exists() and datetime.now().timestamp() - cache.stat().st_mtime < max_cache_age_h * 3600:
        df = pd.read_csv(cache, index_col=0, parse_dates=True)
        if len(df) and df.index[0] <= pd.Timestamp(start) + timedelta(days=10):
            return df.loc[start:end]
    errors = []
    try:
        import FinanceDataReader as fdr
        df = _norm(fdr.DataReader(ticker, start, end))
    except Exception as e:  # noqa: BLE001 - 다음 소스로 넘어감
        errors.append(f"FinanceDataReader: {e}")
        try:
            from pykrx import stock
            df = _norm(stock.get_market_ohlcv(start.replace("-", ""), end.replace("-", ""), ticker))
        except Exception as e2:  # noqa: BLE001
            errors.append(f"pykrx: {e2}")
            raise DataError(f"{ticker} 일봉을 받을 수 없음 → " + " | ".join(errors)) from e2
    if df.empty:
        raise DataError(f"{ticker} 데이터 없음")
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(cache)
    return df


def synthetic(n: int = 1500, seed: int = 7, start: str = "2019-01-02", s0: float = 30_000) -> pd.DataFrame:
    """국면이 바뀌는 가상 시세(테스트·데모 전용, 실제 성과 판단에 쓰지 말 것)."""
    rng = np.random.default_rng(seed)
    regimes = [(0.0006, 0.010), (0.0, 0.012), (-0.0003, 0.022), (-0.004, 0.035)]
    mu, sig, rets = *regimes[0], []
    for _ in range(n):
        if rng.random() < 0.02:
            mu, sig = regimes[rng.choice(4, p=[0.45, 0.3, 0.17, 0.08])]
        rets.append(rng.normal(mu, sig))
    close = s0 * np.exp(np.cumsum(rets))
    open_ = close * np.exp(rng.normal(0, 0.004, n))
    high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.006, n)))
    low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.006, n)))
    vol = rng.integers(200_000, 2_000_000, n).astype(float)
    idx = pd.bdate_range(start, periods=n)
    return pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol}, index=idx)
