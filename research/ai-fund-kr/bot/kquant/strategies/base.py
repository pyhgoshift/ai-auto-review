"""전략 공통 인터페이스.

모든 판단은 '일봉 종가 i 시점'의 정보만 쓴다(미래 데이터 사용 금지).
실행(주문)은 다음 거래일에 이루어진다.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from ..indicators import atr, rsi, sma


@dataclass
class Entry:
    stop_distance: float   # 진입가 - 스톱 (원)
    reason: str
    size_mult: float = 1.0


class Strategy:
    name = "base"
    allows_entry = True

    def __init__(self, params: dict):
        self.p = params or {}

    @staticmethod
    def indicators(df: pd.DataFrame) -> pd.DataFrame:
        """모든 전략이 공유하는 지표를 한 번에 계산."""
        c = df["Close"]
        out = df.copy()
        out["atr20"] = atr(df, 20)
        out["ma5"] = sma(c, 5)
        out["ma20"] = sma(c, 20)
        out["ma60"] = sma(c, 60)
        out["ma120"] = sma(c, 120)
        out["rsi2"] = rsi(c, 2)
        for n in (20, 40, 60):
            out[f"hh{n}"] = c.shift(1).rolling(n, min_periods=n).max()  # 직전 n일 최고 종가(당일 제외)
        out["value20"] = (c * df["Volume"]).rolling(20, min_periods=1).mean()
        return out

    def entry(self, ind: pd.DataFrame, i: int) -> Entry | None:  # pragma: no cover - 인터페이스
        return None

    def exit(self, ind: pd.DataFrame, i: int, pos: dict) -> str | None:
        return None

    def trail(self, ind: pd.DataFrame, i: int, pos: dict) -> float | None:
        return None
