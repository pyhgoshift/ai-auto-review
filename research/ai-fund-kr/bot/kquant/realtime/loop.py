"""장중 러너: 이벤트 → 상태 엔진 → 판단 → 게이트 → 하드 리스크 → 주문, 그리고 기록.

- 신규 진입은 schema.entry_gate + risk.pre_order_check를 모두 통과해야 한다.
- 손절(스톱)·당일 청산(flatten_at)은 정지 상태에서도 나간다(위험 감소 주문).
- 보정 전(섀도 모드)에는 진입하지 않고 예측·봉만 기록해 장후 브라이어 복기에 쓴다.
"""
from __future__ import annotations

import logging
import math
import random
from datetime import datetime, timedelta
from typing import Callable

from ..broker.base import Broker
from ..notifier import Notifier
from ..risk import OrderIntent, Snapshot as RiskSnap, account_breaches, pre_order_check
from ..state import State
from ..ticks import add_ticks, round_down, tick_size
from .brier import PredictionLog
from .events import Book, Status, Trade
from .schema import Decision, entry_gate, escalation, size_qty
from .scorer import CodeScorer, PlattCalibrator
from .state_engine import MARKET, Snapshot, StateEngine

log = logging.getLogger("kquant")
FILTER_PREFIX = ("매매 금지 종목", "당일 등락률", "종목 비중", "보유 종목 수", "수량 또는")


class IntradayRunner:
    def __init__(self, cfg: dict, broker: Broker, state: State, notifier: Notifier, prev_close: dict[str, float],
                 clock: Callable[[], datetime] | None = None, judge=None):
        self.cfg, self.b, self.st, self.n = cfg, broker, state, notifier
        self.rt, self.r = cfg["realtime"], cfg["risk"]
        self.asset = cfg["universe"]["asset_type"]
        self.slip = int(cfg["costs"]["slippage_ticks"])
        self.eng = StateEngine(prev_close, self.asset)
        self.clock = clock or (lambda: self.eng.clock)
        self.cal = PlattCalibrator(f"{cfg['state_dir']}/realtime_calibration.json", self.rt["calibration_min_samples"])
        self.scorer = CodeScorer(self.rt, self.r, self.cal)
        self.judge = judge
        self.log = PredictionLog(cfg["state_dir"])
        self.paused: str | None = None        # 시장 수준 상위 검토 대기(신규 진입만 중지)
        self.escalated: set[tuple] = set()
        self.exited: set[str] = set()         # 당일 청산한 종목: 같은 날 재진입 금지(손절 후 되사기 방지)
        self._acct_t: str | None = None
        self.decisions: list[Decision] = []   # 테스트·디버그용(마지막 봉)

    # ── 입력 ─────────────────────────────────────────
    def on_events(self, evs) -> None:
        for ev in evs:
            self._handle(self.eng.on_event(ev))

    def tick(self, now: datetime) -> None:
        self._handle(self.eng.tick(now))

    # ── 봉 마감 처리 ────────────────────────────────
    def _refresh_account(self, t: str) -> None:
        if self._acct_t == t:
            return
        self._acct_t = t
        bal = self.b.get_balance()
        today = self.eng.clock.date().isoformat()
        if self.st["day_start"]["date"] != today:
            self.st["day_start"] = {"date": today, "equity": bal.equity}
        self.st["peak_equity"] = max(float(self.st["peak_equity"] or 0), bal.equity)
        a = self.eng.acct
        a.equity, a.peak_equity, a.day_start_equity = bal.equity, self.st["peak_equity"], self.st["day_start"]["equity"]
        a.positions = {c: {"qty": h.qty, "avg": h.avg_price} for c, h in bal.holdings.items()}
        self._bal = bal
        self._reconcile(bal, t)
        rs = self._risk_snap(None)
        br = account_breaches(rs, self.r)
        if br and not self.st["halted"]:
            self.brake(br)

    def _reconcile(self, bal, t: str) -> None:
        """잔고와 장중 포지션 대조(체결통보 미구독이므로 봉마다 잔고로 확인).
        - 2분이 지나도 잔고에 없으면 미체결로 보고 해당 주문 취소 후 포지션 기록 삭제
        - 부분 체결이면 수량을 잔고 기준으로 맞춘다"""
        for code, pos in list(self.st["intraday"].items()):
            h = bal.holdings.get(code)
            if h and h.qty != pos["qty"]:
                pos["qty"] = h.qty
            elif not h:
                age = (datetime.strptime(t, "%H:%M") - datetime.strptime(pos["t"], "%H:%M")).seconds // 60
                if age >= 2:
                    mine = [o for o in self.st["open_orders"] if o["ticker"] == code]
                    self.b.cancel_all(mine)
                    self.st["open_orders"] = [o for o in self.st["open_orders"] if o["ticker"] != code]
                    self.st["intraday"].pop(code)
                    self.st.journal("UNFILLED", ticker=code, layer="intraday", cancelled=len(mine))

    def _handle(self, snaps: list[Snapshot]) -> None:
        if not snaps:
            return
        day = self.eng.clock.date().isoformat()
        self._refresh_account(snaps[0].t)
        regime = self.st["regime"]["confirmed"]
        self.decisions = []
        for s in snaps:
            self.log.write("bar", day, {"code": s.code, "t": s.t, "close": s.px})
            dec = self.scorer.score(s, regime)
            if self.judge and dec.direction == "long" and dec.setup_quality >= self.rt["min_setup_quality"] \
                    and not dec.flow_alert:
                dec = self.judge.review(s, dec)
            self.decisions.append(dec)
            self.log.write("pred", day, {"code": s.code, "t": s.t, "px": s.px, "raw": dec.raw, "p": dec.confidence,
                                         "calibrated": dec.calibrated, "direction": dec.direction,
                                         "q": dec.setup_quality, "flow": dec.flow_alert, "risk": dec.risk_state,
                                         "src": dec.source})
            self._manage_exit(s)
            holding = s.code in self.st["intraday"]
            esc = escalation(dec, self.eng.market_flags, holding, self.rt)
            if esc:
                self._escalate(day, s, dec, esc)
                continue
            self._maybe_enter(s, dec)
        self.st.save()

    def _escalate(self, day: str, s: Snapshot, dec: Decision, why: str) -> None:
        market = why.startswith(("국면", "서킷"))
        key = (day, "MARKET" if market else s.code, why.split()[0])
        if market:
            self.paused = why
        if key in self.escalated:
            return
        self.escalated.add(key)
        self.log.write("esc", day, {"code": s.code, "t": s.t, "why": why, "snapshot": s.compact(),
                                    "decision": dec.to_dict()})
        self.n.send(f"🔎 상위 검토 요청({s.code} {s.t}): {why}. 신규 진입 중지"
                    f"{'(시장 전체)' if market else '(해당 종목)'} → var/realtime/esc_{day}.jsonl", "ESCALATE")

    # ── 리스크 스냅샷 ───────────────────────────────
    def _risk_snap(self, s: Snapshot | None) -> RiskSnap:
        bal = self._bal
        ts = self.eng.t[s.code].last_ts if s else None
        flags = {s.code: ", ".join(s.flags)} if (s and s.flags) else {}
        return RiskSnap(now=self.clock(), equity=bal.equity, peak_equity=self.st["peak_equity"],
                        day_start_equity=self.st["day_start"]["equity"],
                        position_value={c: h.value for c, h in bal.holdings.items()},
                        quote_time=ts, change_pct=(s.chg or 0.0) if s else 0.0,
                        blocked={**self.st["blocklist"], **flags}, halted=self.st["halted"])

    def brake(self, reasons: list[str]) -> None:
        n = self.b.cancel_all(self.st["open_orders"])
        self.st["open_orders"] = []
        self.st["halted"] = " / ".join(reasons)
        self.st.journal("BRAKE", reasons=reasons, cancelled=n, layer="intraday")
        self.st.save()
        self.n.send(f"🚨 비상정지(장중): {self.st['halted']}\n미체결 {n}건 취소, 스톱·당일청산은 유지. "
                    "점검 후 `python -m kquant resume --confirm`.", "BRAKE")

    # ── 청산 ────────────────────────────────────────
    def _manage_exit(self, s: Snapshot) -> None:
        pos = self.st["intraday"].get(s.code)
        if not pos:
            return
        why = None
        if s.px <= pos["stop"]:
            why = f"스톱 {pos['stop']:,} 이탈(현재 {s.px:,.0f})"
        elif s.t >= self.rt["flatten_at"]:
            why = f"당일 청산({self.rt['flatten_at']})"
        if not why:
            return
        limit = add_ticks(s.px, -self.slip, self.asset)
        o = OrderIntent(s.code, "sell", pos["qty"], limit)
        fails = pre_order_check(o, self._risk_snap(s), self.r)
        if fails:
            self.n.send(f"⚠ {s.code} 장중 매도 보류({why}): {'; '.join(fails)}", "WARN")
            return
        res = self.b.place_limit(s.code, "sell", pos["qty"], limit)
        self.st.journal("SELL", ticker=s.code, qty=pos["qty"], limit=limit, why=why, ok=res.ok, layer="intraday")
        if res.ok and res.filled_qty:
            self.st["intraday"].pop(s.code)
            self.exited.add(s.code)
            self.log.write("fill", self.eng.clock.date().isoformat(),
                           {"code": s.code, "t": s.t, "side": "sell", "qty": pos["qty"], "px": limit, "why": why,
                            "pnl_pct": round((limit / pos["entry"] - 1) * 100, 3)})
            self.n.send(f"장중 매도 {s.code} {pos['qty']}주 @{limit:,} ({why})")
        elif res.ok:
            self.st["open_orders"].append({"order_id": res.order_id, "org_no": res.org_no, "ticker": s.code,
                                           "side": "sell"})
        else:
            self.n.send(f"⚠ 장중 매도 실패 {s.code}: {res.message}", "WARN")

    # ── 진입 ────────────────────────────────────────
    def _maybe_enter(self, s: Snapshot, dec: Decision) -> None:
        if self.st["halted"] or self.paused:
            return
        if not (self.rt["entry_window"][0] <= s.t <= self.rt["entry_window"][1]):
            return
        if s.code in self.exited or s.code in self.st["intraday"] or s.code in self.st["positions"] or \
                any(o["ticker"] == s.code for o in self.st["open_orders"]):
            return
        if any(k[1] == s.code for k in self.escalated):
            return
        gate = entry_gate(dec, self.rt)
        if gate:
            return
        ref = s.mid or s.px
        limit = add_ticks(ref, self.slip, self.asset)
        dist = max((s.atr or 0) * self.rt["stop_atr_mult"], self.rt["min_stop_ticks"] * tick_size(limit, self.asset))
        stop = round_down(limit - dist, self.asset)
        bal = self._bal
        qty, binding = size_qty(bal.equity, bal.cash, limit, stop, dec.confidence, self.rt["payoff_ratio"],
                                self.r, self.rt, dec.calibrated)
        o = OrderIntent(s.code, "buy", qty, limit, stop)
        fails = pre_order_check(o, self._risk_snap(s), self.r)
        safety = [f for f in fails if not f.startswith(FILTER_PREFIX)]
        if safety:
            self.brake([f"{s.code}: " + f for f in safety])
            return
        if fails:
            self.st.journal("SKIP", ticker=s.code, reasons=fails, layer="intraday")
            return
        res = self.b.place_limit(s.code, "buy", qty, limit)
        self.st.journal("BUY", ticker=s.code, qty=qty, limit=limit, stop=stop, layer="intraday", sizing=binding,
                        p=dec.confidence, q=dec.setup_quality, why=dec.rationale, ok=res.ok, msg=res.message)
        if not res.ok:
            self.n.send(f"⚠ 장중 매수 실패 {s.code}: {res.message}", "WARN")
            return
        self.st["intraday"][s.code] = {"qty": qty, "entry": limit, "stop": stop, "t": s.t}
        if not res.filled_qty:
            self.st["open_orders"].append({"order_id": res.order_id, "org_no": res.org_no, "ticker": s.code,
                                           "side": "buy"})
        self.log.write("fill", self.eng.clock.date().isoformat(),
                       {"code": s.code, "t": s.t, "side": "buy", "qty": qty, "px": limit, "stop": stop,
                        "p": dec.confidence, "sizing": binding})
        self.n.send(f"장중 매수 {s.code} {qty}주 @{limit:,} 스톱 {stop:,} (p={dec.confidence:.2f}, "
                    f"q={dec.setup_quality}, 크기 기준={binding})")


# ── 데모/리플레이용 가상 이벤트 (성과 판단 금지) ──────────────
def synthetic_events(codes: dict[str, float], day: datetime, seed: int = 7, start="09:00", end="15:20",
                     drift: float = 0.0, vi_at: tuple[str, str] | None = None):
    """종목별 1초 간격 랜덤워크 체결 + 5호가. drift>0이면 상승 추세(파이프라인 점검용)."""
    rng = random.Random(seed)
    h0, m0 = map(int, start.split(":"))
    h1, m1 = map(int, end.split(":"))
    t = day.replace(hour=h0, minute=m0, second=0, microsecond=0)
    t_end = day.replace(hour=h1, minute=m1, second=0, microsecond=0)
    px = dict(codes)
    while t < t_end:
        for c in codes:
            if rng.random() < 0.5:
                continue
            px[c] = max(100.0, px[c] * math.exp(rng.gauss(drift, 0.0006)))
            p = round_down(px[c], "etf")
            tk = tick_size(p, "etf")
            side = 1 if rng.random() < 0.55 + drift * 200 else -1
            yield Trade(c, t, float(p), rng.randint(1, 300), 0, 100 + rng.gauss(10 + drift * 2e4, 15), side)
            if rng.random() < 0.3:
                yield Book(c, t, [(p + tk * (i + 1), rng.randint(100, 3000)) for i in range(5)],
                           [(p - tk * i, rng.randint(100, 3000) + (800 if drift > 0 else 0)) for i in range(5)])
            if vi_at and c == vi_at[0] and t.strftime("%H:%M:%S") == vi_at[1] + ":00":
                yield Status(c, t, "VI", True)
        t += timedelta(seconds=1)
    yield Status(MARKET, t_end + timedelta(minutes=1), "CLOSE", True)
