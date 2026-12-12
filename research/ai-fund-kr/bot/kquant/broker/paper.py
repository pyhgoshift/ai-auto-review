"""로컬 모의 증권사. API 키 없이 로직을 시험할 때 쓴다(지정가가 현재가를 넘으면 즉시 체결)."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Callable

from .base import Balance, Broker, Holding, OrderResult, Quote


class PaperBroker(Broker):
    name = "paper"

    def __init__(self, state_dir: str, price_fn: Callable[[str], tuple[float, float]], costs: dict,
                 asset_type: str = "etf", initial_cash: float = 10_000_000, clock: Callable[[], datetime] = datetime.now):
        self.path = Path(state_dir) / "paper_account.json"
        self.price_fn, self.costs, self.asset_type, self.clock = price_fn, costs, asset_type, clock
        if self.path.exists():
            self.acct = json.loads(self.path.read_text(encoding="utf-8"))
        else:
            self.acct = {"cash": float(initial_cash), "holdings": {}, "seq": 0}
            self._save()

    def _save(self):
        self.path.write_text(json.dumps(self.acct, ensure_ascii=False, indent=2), encoding="utf-8")

    def get_quote(self, ticker):
        price, chg = self.price_fn(ticker)
        return Quote(ticker, float(price), float(chg), self.clock(), [])

    def get_balance(self):
        hs = {}
        for t, h in self.acct["holdings"].items():
            price, _ = self.price_fn(t)
            hs[t] = Holding(h["qty"], h["avg_price"], float(price))
        equity = self.acct["cash"] + sum(h.value for h in hs.values())
        return Balance(self.acct["cash"], equity, hs)

    def place_limit(self, ticker, side, qty, price):
        cur, _ = self.price_fn(ticker)
        if (side == "buy" and price < cur) or (side == "sell" and price > cur):
            return OrderResult(False, message="미체결(지정가가 현재가에 닿지 않음) - paper는 미체결 주문을 보관하지 않음")
        gross = qty * price
        fee = gross * self.costs["commission_pct"] / 100
        h = self.acct["holdings"].get(ticker, {"qty": 0, "avg_price": 0.0})
        if side == "buy":
            if gross + fee > self.acct["cash"]:
                return OrderResult(False, message="현금 부족")
            h["avg_price"] = (h["avg_price"] * h["qty"] + gross) / (h["qty"] + qty)
            h["qty"] += qty
            self.acct["cash"] -= gross + fee
        else:
            if qty > h["qty"]:
                return OrderResult(False, message="보유 수량 부족")
            tax_pct = self.costs["sell_tax_pct_etf"] if self.asset_type == "etf" else self.costs["sell_tax_pct_stock"]
            self.acct["cash"] += gross - fee - gross * tax_pct / 100
            h["qty"] -= qty
        if h["qty"] > 0:
            self.acct["holdings"][ticker] = h
        else:
            self.acct["holdings"].pop(ticker, None)
        self.acct["seq"] += 1
        self._save()
        return OrderResult(True, order_id=f"P{self.acct['seq']:06d}", message="체결", filled_qty=qty, filled_price=price)

    def cancel(self, order):
        return True  # 즉시 체결 방식이라 미체결 주문 없음
