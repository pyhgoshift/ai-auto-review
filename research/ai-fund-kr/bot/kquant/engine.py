"""매매 엔진: 장전 준비 → 진입/청산 → 장중 감시 → 장후 정산.

정지(halt) 규칙
- 안전 항목 실패(낙폭·당일손실·데이터 지연·스톱 누락·거래당 리스크 초과·시간 외 주문) → 미체결 취소, 봇 정지, 경보.
  정지 중에도 보유 종목 스톱(손절)은 계속 집행한다. 재개는 사람이 `python -m kquant resume --confirm`.
- 종목 필터 항목(매매 금지 종목, 급등락, 비중·종목 수 한도, 수량 0) → 그 주문만 건너뛰고 기록.
"""
from __future__ import annotations

import csv
import logging
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable

import pandas as pd

from . import strategies as S
from .broker.base import Broker
from .notifier import Notifier
from .regime import KOR, classify, today_line
from .risk import OrderIntent, Snapshot, account_breaches, daily_loss_pct, drawdown_pct, pre_order_check, size_position
from .state import State
from .ticks import add_ticks

log = logging.getLogger("kquant")

FILTER_PREFIX = ("매매 금지 종목", "당일 등락률", "종목 비중", "보유 종목 수", "수량 또는")


class Engine:
    def __init__(self, cfg: dict, broker: Broker, state: State, notifier: Notifier,
                 history_fn: Callable[[str], pd.DataFrame], clock: Callable[[], datetime] = datetime.now,
                 blocklist_fn: Callable[[], dict] | None = None):
        self.cfg, self.b, self.st, self.n = cfg, broker, state, notifier
        self.history, self.clock, self.blocklist_fn = history_fn, clock, blocklist_fn
        self.strats = S.build(cfg["strategies"])
        self.r = cfg["risk"]
        self.asset = cfg["universe"]["asset_type"]
        self.slip = int(cfg["costs"]["slippage_ticks"])

    # ── 공통 ─────────────────────────────────────────
    def _marks(self, equity: float) -> None:
        today = self.clock().date().isoformat()
        if self.st["day_start"]["date"] != today:
            self.st["day_start"] = {"date": today, "equity": equity}
        self.st["peak_equity"] = max(float(self.st["peak_equity"] or 0), equity)

    def _snap(self, bal, quote=None) -> Snapshot:
        return Snapshot(
            now=self.clock(), equity=bal.equity, peak_equity=self.st["peak_equity"],
            day_start_equity=self.st["day_start"]["equity"],
            position_value={t: h.value for t, h in bal.holdings.items()},
            quote_time=quote.ts if quote else None, change_pct=quote.change_pct if quote else 0.0,
            blocked={**self.st["blocklist"], **({quote.ticker: ", ".join(quote.flags)} if quote and quote.flags else {})},
            halted=self.st["halted"])

    def brake(self, reasons: list[str]) -> None:
        n = self.b.cancel_all(self.st["open_orders"])
        self.st["open_orders"] = []
        self.st["halted"] = " / ".join(reasons)
        self.st.journal("BRAKE", reasons=reasons, cancelled=n)
        self.st.save()
        self.n.send(f"🚨 비상정지: {self.st['halted']}\n미체결 {n}건 취소, 보유분 스톱은 유지. "
                    "점검 후 `python -m kquant resume --confirm`으로 수동 재개.", "BRAKE")

    def _sell_all(self, ticker: str, qty: int, why: str) -> bool:
        q = self.b.get_quote(ticker)
        bal = self.b.get_balance()
        limit = add_ticks(q.price, -self.slip, self.asset)
        o = OrderIntent(ticker, "sell", qty, limit)
        fails = pre_order_check(o, self._snap(bal, q), self.r)
        if fails:
            self.n.send(f"⚠ {ticker} 매도 보류({why}): {'; '.join(fails)}", "WARN")
            return False
        res = self.b.place_limit(ticker, "sell", qty, limit)
        self.st.journal("SELL", ticker=ticker, qty=qty, limit=limit, why=why, ok=res.ok, msg=res.message, odno=res.order_id)
        if res.ok:
            if not res.filled_qty:
                self.st["open_orders"].append({"order_id": res.order_id, "org_no": res.org_no, "ticker": ticker, "side": "sell"})
            self.n.send(f"매도 {ticker} {qty}주 @{limit:,} ({why})")
            if res.filled_qty:
                self.st["positions"].pop(ticker, None)
        else:
            self.n.send(f"⚠ 매도 실패 {ticker}: {res.message}", "WARN")
        return res.ok

    # ── 07:30 장전 준비 ──────────────────────────────
    def premarket(self) -> str:
        u = self.cfg["universe"]
        bal = self.b.get_balance()
        self._marks(bal.equity)
        table = classify(self.history(u["regime_proxy"]), self.cfg["regime"])
        regime = table["regime"].iloc[-1]
        self.st["regime"] = {"confirmed": regime, "line": today_line(table)}

        block_note = ""
        if self.blocklist_fn:
            try:
                new = self.blocklist_fn()
                added = sorted(set(new) - set(self.st["blocklist"]))
                self.st["blocklist"] = new
                block_note = f"매매 금지 {len(new)}종목(신규 {len(added)}: {', '.join(added[:5])})"
            except Exception as e:  # noqa: BLE001
                block_note = f"⚠ 공시 필터 갱신 실패({type(e).__name__}) → 전일 목록 유지"
                if self.asset == "stock":
                    block_note += ", 오늘 개별종목 신규 매수 중지"

        entries, exits = [], []
        strat = self.strats[regime]
        allow_entries = strat.allows_entry and not ("신규 매수 중지" in block_note)
        for t in u["tickers"]:
            try:
                ind = S.Strategy.indicators(self.history(t))
            except Exception as e:  # noqa: BLE001
                self.n.send(f"⚠ {t} 데이터 실패: {e}", "WARN")
                continue
            last = len(ind) - 1
            meta = self.st["positions"].get(t)
            if meta:
                why = self.strats[meta["strategy"]].exit(ind, last, meta)
                if why:
                    exits.append({"ticker": t, "why": why})
                continue
            if not allow_entries or ind["value20"].iloc[-1] < u["min_avg_value_krw"]:
                continue
            e = strat.entry(ind, last)
            if e:
                entries.append({"ticker": t, "strategy": regime, "stop_distance": float(e.stop_distance),
                                "reason": e.reason, "size_mult": e.size_mult, "signal_close": float(ind["Close"].iloc[-1])})
        self.st["pending_entries"], self.st["pending_exits"] = entries, exits
        self.st.save()

        msg = self.report(bal, extra=[block_note] if block_note else [])
        self.n.send(msg, "REPORT")
        return msg

    # ── 09:10 (긴장 국면은 10:00) 진입·청산 ──────────
    def entries(self) -> None:
        for ex in list(self.st["pending_exits"]):
            h = self.b.get_balance().holdings.get(ex["ticker"])
            if h and self._sell_all(ex["ticker"], h.qty, ex["why"]):
                self.st["pending_exits"].remove(ex)
        regime = self.st["regime"]["confirmed"]
        if self.st["halted"] or not self.st["pending_entries"]:
            self.st.save()
            return
        if regime == "nervous" and self.clock().strftime("%H:%M") < self.cfg["schedule"]["nervous_entry_after"]:
            self.st.save()
            return  # 10시 이후 다시 호출됨
        for sig in self.st["pending_entries"]:
            t = sig["ticker"]
            bal = self.b.get_balance()
            q = self.b.get_quote(t)
            limit = add_ticks(q.price, self.slip, self.asset)
            stop = limit - sig["stop_distance"]
            qty = size_position(bal.equity, bal.cash, limit, stop, self.r, sig["size_mult"])
            o = OrderIntent(t, "buy", qty, limit, stop)
            fails = pre_order_check(o, self._snap(bal, q), self.r)
            safety = [f for f in fails if not f.startswith(FILTER_PREFIX)]
            if safety:
                self.brake([f"{t}: " + f for f in safety])
                return
            if fails:
                self.st.journal("SKIP", ticker=t, reasons=fails)
                self.n.send(f"진입 건너뜀 {t}: {'; '.join(fails)}")
                continue
            res = self.b.place_limit(t, "buy", qty, limit)
            self.st.journal("BUY", ticker=t, qty=qty, limit=limit, stop=stop, strategy=sig["strategy"],
                            reason=sig["reason"], ok=res.ok, msg=res.message, odno=res.order_id)
            if not res.ok:
                self.n.send(f"⚠ 매수 실패 {t}: {res.message}", "WARN")
                continue
            self.st["positions"][t] = {"strategy": sig["strategy"], "entry_price": limit, "stop": stop,
                                       "entry_date": self.clock().date().isoformat(), "highest_close": limit, "bars_held": 0}
            if not res.filled_qty:
                self.st["open_orders"].append({"order_id": res.order_id, "org_no": res.org_no, "ticker": t, "side": "buy"})
            self.n.send(f"매수 {t} {qty}주 @{limit:,} 스톱 {stop:,.0f} [{KOR[sig['strategy']]}] {sig['reason']}")
        self.st["pending_entries"] = []
        self.st.save()

    # ── 장중 5분마다: 브레이커·스톱 감시 ─────────────
    def monitor(self) -> None:
        bal = self.b.get_balance()
        self._marks(bal.equity)
        breaches = account_breaches(self._snap(bal), self.r)
        if breaches and not self.st["halted"]:
            self.brake(breaches)
        pos = self.st["positions"]
        for t in [t for t in pos if t not in bal.holdings and not any(o["ticker"] == t for o in self.st["open_orders"])]:
            pos.pop(t)   # 이미 청산된 포지션 정리
        for t, h in bal.holdings.items():
            if t in self.st["intraday"]:
                continue   # 장중 계층(realtime/loop.py)이 자체 스톱·당일 청산으로 관리
            meta = pos.get(t)
            if meta is None:   # 봇이 모르는 보유분(수동 매수 등) → 보호 스톱 부여 후 경고
                meta = pos[t] = {"strategy": "calm", "entry_price": h.avg_price, "stop": h.avg_price * 0.92,
                                 "entry_date": self.clock().date().isoformat(), "highest_close": h.price,
                                 "bars_held": 0, "orphan": True}
                self.n.send(f"⚠ 봇이 모르는 보유 종목 {t} 발견 → 보호 스톱 -8% 설정. AUDITOR 확인 필요", "WARN")
            if any(o["ticker"] == t and o["side"] == "sell" for o in self.st["open_orders"]):
                continue   # 이미 매도 주문이 나가 있음
            q = self.b.get_quote(t)
            if q.price <= meta["stop"]:
                self._sell_all(t, h.qty, f"스톱 {meta['stop']:,.0f} 이탈(현재 {q.price:,.0f})")
        self.st.save()

    # ── 15:40 장후 정산 ──────────────────────────────
    def eod(self) -> str:
        bal = self.b.get_balance()
        self._marks(bal.equity)
        for t, meta in self.st["positions"].items():
            try:
                ind = S.Strategy.indicators(self.history(t))
            except Exception:  # noqa: BLE001
                continue
            i = len(ind) - 1
            meta["highest_close"] = max(meta["highest_close"], float(ind["Close"].iloc[-1]))
            meta["bars_held"] = int(meta.get("bars_held", 0)) + 1
            new = self.strats[meta["strategy"]].trail(ind, i, meta)
            if new and new > meta["stop"]:
                meta["stop"] = float(new)   # 스톱은 올리기만 한다
        self.st["open_orders"] = []          # 당일 미체결은 장 마감으로 소멸
        f = Path(self.st.dir) / "equity.csv"
        new_file = not f.exists()
        with f.open("a", newline="") as fh:
            w = csv.writer(fh)
            if new_file:
                w.writerow(["date", "equity", "cash", "drawdown_pct", "regime"])
            dd = drawdown_pct(self._snap(bal))
            w.writerow([self.clock().date().isoformat(), round(bal.equity), round(bal.cash), round(dd, 2),
                        self.st["regime"]["confirmed"]])
        self.st.save()
        msg = "장후 정산\n" + self.report(bal)
        self.n.send(msg, "REPORT")
        return msg

    def resume(self) -> None:
        self.st.journal("RESUME", was=self.st["halted"])
        self.st["halted"] = None
        self.st.save()
        self.n.send("▶ 사람이 봇을 재개했습니다.")

    # ── 보고서 ───────────────────────────────────────
    def report(self, bal, extra: list[str] | None = None) -> str:
        s = self._snap(bal)
        dd, dl = drawdown_pct(s), daily_loss_pct(s)
        lines = [
            f"국면: {self.st['regime']['line']}",
            f"자산 {bal.equity:,.0f}원 | 현금 {bal.cash:,.0f}원 | 보유 {len(bal.holdings)}종목",
            f"브레이커까지: 낙폭 {dd:.1f}%/{self.r['max_drawdown_pct']}% · 당일손실 {dl:.1f}%/{self.r['daily_loss_pct']}%",
            f"상태: {'⛔ 정지 - ' + self.st['halted'] if self.st['halted'] else '정상'}",
        ]
        if self.st["pending_entries"]:
            lines.append("진입 후보: " + ", ".join(f"{e['ticker']}({e['reason']})" for e in self.st["pending_entries"]))
        if self.st["pending_exits"]:
            lines.append("청산 예정: " + ", ".join(f"{e['ticker']}({e['why']})" for e in self.st["pending_exits"]))
        for t, m in self.st["positions"].items():
            lines.append(f"보유 {t}: 진입 {m['entry_price']:,.0f} / 스톱 {m['stop']:,.0f} [{KOR.get(m['strategy'], m['strategy'])}]")
        return "\n".join(lines + (extra or []))
