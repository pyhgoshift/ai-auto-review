"""체결 → N분봉 집계. 인과 규칙: 봉은 경계 시각을 지난 '다음' 이벤트(또는 시계)가 와야 닫힌다.

닫힌 봉에는 경계 이전에 도착한 체결만 들어 있으므로 미래 정보가 섞이지 않는다.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass
class Bar:
    code: str
    start: datetime
    end: datetime          # 봉 종료 시각(이 시각 이후에만 사용 가능)
    open: float
    high: float
    low: float
    close: float
    volume: int
    value: float           # 거래대금 합계
    buy_vol: int = 0
    sell_vol: int = 0

    @property
    def vwap(self) -> float:
        return self.value / self.volume if self.volume else self.close


def bucket_start(ts: datetime, minutes: int) -> datetime:
    m = (ts.hour * 60 + ts.minute) // minutes * minutes
    return ts.replace(hour=m // 60, minute=m % 60, second=0, microsecond=0)


class BarBuilder:
    def __init__(self, code: str, minutes: int = 1):
        self.code, self.minutes = code, minutes
        self.cur: Bar | None = None
        self.last_ts: datetime | None = None
        self.dropped = 0     # 시각이 거꾸로 왔거나 이미 닫힌 봉에 속하는 체결(버림)
        self.closed_until: datetime | None = None   # 이 시각 이전 구간은 이미 닫힘

    def advance(self, now: datetime) -> list[Bar]:
        """시계가 now까지 흘렀음을 알린다. 경계를 지난 봉을 닫아 반환."""
        if self.cur and now >= self.cur.end:
            b, self.cur = self.cur, None
            self.closed_until = b.end
            return [b]
        return []

    def on_trade(self, ts: datetime, price: float, qty: int, side: int = 0) -> list[Bar]:
        if self.last_ts and ts < self.last_ts:
            self.dropped += 1
            return []
        self.last_ts = ts
        closed = self.advance(ts)
        if self.closed_until and ts < self.closed_until:
            self.dropped += 1     # 늦게 도착한 체결: 이미 확정된 봉을 고치지 않는다
            return closed
        if self.cur is None:
            s = bucket_start(ts, self.minutes)
            self.cur = Bar(self.code, s, s + timedelta(minutes=self.minutes), price, price, price, price, 0, 0.0)
        b = self.cur
        b.high, b.low, b.close = max(b.high, price), min(b.low, price), price
        b.volume += qty
        b.value += price * qty
        if side > 0:
            b.buy_vol += qty
        elif side < 0:
            b.sell_vol += qty
        return closed
