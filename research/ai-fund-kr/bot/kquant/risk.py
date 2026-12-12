"""비상정지(브레이커)와 포지션 크기 계산.

모든 주문은 pre_order_check()를 통과해야 한다. 실패 사유가 하나라도 있으면 주문하지 않는다.
- 매수(위험 증가 주문): 모든 항목 점검
- 매도(위험 감소 주문, 스톱·청산): 주문 시간·가격·데이터 신선도만 점검 → 정지 상태에서도 손절은 나간다
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, time


@dataclass
class OrderIntent:
    ticker: str
    side: str            # "buy" | "sell"
    qty: int
    limit_price: float
    stop_price: float | None = None


@dataclass
class Snapshot:
    now: datetime
    equity: float
    peak_equity: float
    day_start_equity: float
    position_value: dict = field(default_factory=dict)   # ticker -> 평가금액
    quote_time: datetime | None = None
    change_pct: float = 0.0          # 당일 등락률(%)
    blocked: dict = field(default_factory=dict)          # ticker -> 사유
    halted: str | None = None


def drawdown_pct(s: Snapshot) -> float:
    return max(0.0, (1 - s.equity / s.peak_equity) * 100) if s.peak_equity > 0 else 0.0


def daily_loss_pct(s: Snapshot) -> float:
    return max(0.0, (1 - s.equity / s.day_start_equity) * 100) if s.day_start_equity > 0 else 0.0


def _hm(x: str) -> time:
    h, m = x.split(":")
    return time(int(h), int(m))


def in_window(now: datetime, window: list[str]) -> bool:
    return _hm(window[0]) <= now.time() <= _hm(window[1])


def account_breaches(s: Snapshot, r: dict) -> list[str]:
    """계좌 수준 브레이커(주문과 무관하게 장중 상시 점검)."""
    out = []
    if drawdown_pct(s) >= r["max_drawdown_pct"]:
        out.append(f"최대 낙폭 {drawdown_pct(s):.1f}% ≥ {r['max_drawdown_pct']}% (수동 재개 필요)")
    if daily_loss_pct(s) >= r["daily_loss_pct"]:
        out.append(f"당일 손실 {daily_loss_pct(s):.1f}% ≥ {r['daily_loss_pct']}%")
    return out


def pre_order_check(o: OrderIntent, s: Snapshot, r: dict) -> list[str]:
    fails = []
    if not in_window(s.now, r["order_window"]):
        fails.append(f"주문 허용 시간 아님({s.now:%H:%M}, 허용 {r['order_window'][0]}~{r['order_window'][1]})")
    if o.qty <= 0 or not (o.limit_price and o.limit_price > 0):
        fails.append("수량 또는 지정가 오류(시장가 금지)")
    if s.quote_time is None or (s.now - s.quote_time).total_seconds() > r["max_data_age_sec"]:
        fails.append("시세 데이터가 오래됨")
    if o.side == "sell":
        return fails
    # ── 여기부터 매수(위험 증가) 전용 ──
    if s.halted:
        fails.append(f"봇 정지 상태: {s.halted}")
    fails += account_breaches(s, r)
    if o.stop_price is None or not (0 < o.stop_price < o.limit_price):
        fails.append("스톱 미설정 또는 스톱 ≥ 진입가")
    else:
        risk = o.qty * (o.limit_price - o.stop_price) / s.equity * 100
        if risk > r["max_trade_risk_pct"]:
            fails.append(f"거래당 리스크 {risk:.2f}% > {r['max_trade_risk_pct']}%")
    after = s.position_value.get(o.ticker, 0.0) + o.qty * o.limit_price
    if after / s.equity * 100 > r["max_position_pct"]:
        fails.append(f"종목 비중 {after / s.equity * 100:.1f}% > {r['max_position_pct']}%")
    if o.ticker not in s.position_value and len([v for v in s.position_value.values() if v > 0]) >= r["max_positions"]:
        fails.append(f"보유 종목 수 한도({r['max_positions']}) 도달")
    if o.ticker in s.blocked:
        fails.append(f"매매 금지 종목: {s.blocked[o.ticker]}")
    if abs(s.change_pct) > r["max_abs_change_pct"]:
        fails.append(f"당일 등락률 {s.change_pct:+.1f}% (±{r['max_abs_change_pct']}% 초과)")
    return fails


def size_position(equity: float, cash: float, entry: float, stop: float, r: dict, size_mult: float = 1.0) -> int:
    """스톱까지 손실이 자산의 risk_per_trade_pct가 되도록 수량 계산 후 비중·현금 한도로 자른다."""
    per_share = entry - stop
    if per_share <= 0 or entry <= 0:
        return 0
    qty_risk = equity * r["risk_per_trade_pct"] / 100 * size_mult / per_share
    qty_cap = equity * r["max_position_pct"] / 100 / entry
    qty_cash = cash / (entry * 1.001)
    return max(0, int(math.floor(min(qty_risk, qty_cap, qty_cash))))
