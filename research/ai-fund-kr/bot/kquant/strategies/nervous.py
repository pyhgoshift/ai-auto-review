"""긴장(nervous): 추세추종과 같은 신호이지만 포지션 절반, 넓은 스톱. 진입은 오전 10시 이후(엔진에서 처리)."""
from __future__ import annotations

from .base import Entry
from .calm import CalmTrend


class NervousTrend(CalmTrend):
    name = "nervous"

    def entry(self, ind, i):
        e = super().entry(ind, i)
        if e is None:
            return None
        r = ind.iloc[i]
        return Entry(self.p.get("atr_mult", 3.0) * r.atr20, "긴장 국면: " + e.reason, self.p.get("size_mult", 0.5))
