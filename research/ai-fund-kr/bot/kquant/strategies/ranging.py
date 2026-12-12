"""박스권(ranging): 장기 추세 위에서 단기 과매도(RSI2) 역추세 매수, 단기 이평 회복 또는 보유일 초과 시 청산."""
from __future__ import annotations

import math

from .base import Entry, Strategy


class RangingReversion(Strategy):
    name = "ranging"

    def entry(self, ind, i):
        r = ind.iloc[i]
        trend = r.get(f"ma{int(self.p.get('trend_ma', 120))}", r.ma120)
        if any(math.isnan(v) for v in (r.rsi2, r.atr20, trend)):
            return None
        if r.rsi2 < self.p.get("rsi_entry", 10.0) and r.Close > trend:
            return Entry(self.p.get("atr_mult", 2.0) * r.atr20, f"RSI2 {r.rsi2:.0f} 과매도, 장기선 위")
        return None

    def exit(self, ind, i, pos):
        r = ind.iloc[i]
        if not math.isnan(r.ma5) and r.Close > r.ma5:
            return "5일선 회복"
        if pos.get("bars_held", 0) >= int(self.p.get("max_hold", 7)):
            return "최대 보유일 도달"
        return None
