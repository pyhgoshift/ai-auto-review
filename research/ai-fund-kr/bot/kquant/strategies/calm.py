"""평온(calm): 추세추종. 직전 N일 최고 종가 돌파 + 60일선 위에서 매수, ATR 트레일링 스톱."""
from __future__ import annotations

import math

from .base import Entry, Strategy


class CalmTrend(Strategy):
    name = "calm"

    def entry(self, ind, i):
        r = ind.iloc[i]
        n = int(self.p.get("breakout", 20))
        hh = r.get(f"hh{n}")
        if any(map(lambda v: v is None or (isinstance(v, float) and math.isnan(v)), (hh, r.ma60, r.atr20))):
            return None
        if r.Close > hh and r.Close > r.ma60:
            return Entry(self.p.get("atr_mult", 2.0) * r.atr20, f"{n}일 신고가 돌파, 60일선 위")
        return None

    def trail(self, ind, i, pos):
        r = ind.iloc[i]
        if math.isnan(r.atr20):
            return None
        return pos["highest_close"] - self.p.get("trail_mult", 3.0) * r.atr20
