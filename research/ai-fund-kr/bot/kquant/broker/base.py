"""증권사 연결 공통 인터페이스."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Quote:
    ticker: str
    price: float
    change_pct: float          # 전일 대비 등락률(%)
    ts: datetime               # 시세 수신 시각
    flags: list = field(default_factory=list)   # 관리종목·투자경고·거래정지·VI 등 진입 금지 사유


@dataclass
class Holding:
    qty: int
    avg_price: float
    price: float

    @property
    def value(self) -> float:
        return self.qty * self.price


@dataclass
class Balance:
    cash: float
    equity: float
    holdings: dict = field(default_factory=dict)   # ticker -> Holding


@dataclass
class OrderResult:
    ok: bool
    order_id: str = ""
    org_no: str = ""
    message: str = ""
    filled_qty: int = 0
    filled_price: float = 0.0


class Broker:
    name = "base"

    def get_quote(self, ticker: str) -> Quote:
        raise NotImplementedError

    def get_balance(self) -> Balance:
        raise NotImplementedError

    def place_limit(self, ticker: str, side: str, qty: int, price: int) -> OrderResult:
        raise NotImplementedError

    def cancel(self, order: dict) -> bool:
        raise NotImplementedError

    def cancel_all(self, orders: list[dict]) -> int:
        n = 0
        for o in orders:
            try:
                n += bool(self.cancel(o))
            except Exception:  # 취소 실패해도 나머지는 계속 시도
                pass
        return n
