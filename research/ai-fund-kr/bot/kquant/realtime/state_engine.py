"""결정론적 상태 엔진: 체결·호가 이벤트 → 1분봉 → 봉 마감 시점의 수치 스냅샷(≤400토큰).

인과 규칙
1) 이벤트는 도착 순서대로 처리하되, 먼저 시계를 이벤트 시각으로 진행시켜 경계를 넘은 봉을 닫고
   스냅샷을 만든 '뒤에' 그 이벤트를 반영한다 → 스냅샷에는 봉 종료 시각 이전 정보만 들어간다.
2) 시각이 거꾸로 오거나 이미 닫힌 봉에 속하는 늦은 체결은 버리고 개수를 센다(dropped).
3) 장중 외국인·기관 수급은 지연·추정치이므로 스냅샷에 넣지 않고 "flow":"est-n/a"로 표시한다.
스냅샷이 판단 계층(코드 점수기/LLM)이 볼 수 있는 유일한 정보다.
"""
from __future__ import annotations

import json
import math
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import datetime

from ..ticks import round_down, round_up, tick_size
from .bars import Bar, BarBuilder
from .events import Book, Status, Trade

MAX_SNAPSHOT_CHARS = 1600          # ≈400토큰(영문·숫자 JSON 기준 1토큰≈4자). 테스트로 강제
SESSION_MIN = 380                  # 정규장 연속매매 09:00~15:20
MARKET = "MARKET"


@dataclass
class AccountView:
    """러너가 매 봉 갱신하는 계좌 상태(브로커 잔고 기준)."""
    equity: float = 0.0
    peak_equity: float = 0.0
    day_start_equity: float = 0.0
    positions: dict = field(default_factory=dict)   # code -> {"qty", "avg"}

    @property
    def dd_pct(self) -> float:
        return max(0.0, (1 - self.equity / self.peak_equity) * 100) if self.peak_equity else 0.0

    @property
    def day_pnl_pct(self) -> float:
        return (self.equity / self.day_start_equity - 1) * 100 if self.day_start_equity else 0.0


@dataclass
class Snapshot:
    code: str
    t: str                 # 봉 종료 시각 HH:MM (이 시각에 알 수 있는 정보만)
    px: float              # 종가(마지막 체결가)
    mid: float | None
    spr_tk: int | None     # 스프레드(틱 수)
    imb5: float | None     # 5호가 잔량 불균형 (-1 매도우위 ~ +1 매수우위)
    cs: float | None       # 체결강도(%)
    vwap_d: float | None   # VWAP 대비 괴리(%)
    r5: float | None       # 5분 수익률(%)
    r30: float | None      # 30분 수익률(%)
    ma: int                # 1분봉 5MA>20MA 이면 1, 아니면 0, 데이터 부족 -1
    vr: float | None       # 직전 봉 거래량 / 이전 20봉 평균
    rv: float | None       # 실현변동성(연율 %, 1분 수익률 30개)
    atr: float | None      # 1분봉 ATR(14), 원
    chg: float | None      # 전일 대비 등락(%)
    up: float | None       # 상한가까지 남은 거리(%)
    dn: float | None       # 하한가까지 남은 거리(%)
    flags: list            # VI, HALT, WARN:…, DISCLOSURE:…, CB, SIDECAR
    pos: int               # 보유 수량
    ppnl: float | None     # 보유 평가손익(%)
    dpnl: float            # 계좌 당일 손익(%)
    dd: float              # 계좌 고점 대비 낙폭(%)
    age: float             # 스냅샷 시점 기준 마지막 시세 경과(초)
    n: int                 # 확정된 1분봉 개수
    flow: str = "est-n/a"  # 장중 투자자별 수급은 추정치라 미사용

    def compact(self) -> str:
        d = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in asdict(self).items()}
        s = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
        if len(s) > MAX_SNAPSHOT_CHARS:
            d["flags"] = d["flags"][:3]
            s = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
        assert len(s) <= MAX_SNAPSHOT_CHARS, "스냅샷 크기 초과"
        return s


def _pct(a, b):
    return (a / b - 1) * 100 if (a is not None and b) else None


class TickerState:
    def __init__(self, code: str, prev_close: float, asset_type: str = "stock", keep: int = 120):
        self.code, self.prev_close, self.asset = code, float(prev_close), asset_type
        self.upper = round_down(prev_close * 1.30, asset_type)   # 가격제한폭 ±30%
        self.lower = round_up(prev_close * 0.70, asset_type)
        self.bb = BarBuilder(code, 1)
        self.bars: deque[Bar] = deque(maxlen=keep)
        self.book: Book | None = None
        self.strength: float | None = None
        self.last_ts: datetime | None = None
        self.cum_val = 0.0
        self.cum_vol = 0
        self.flags: set[str] = set()

    def close_bars(self, now: datetime) -> list[Bar]:
        out = self.bb.advance(now)
        for b in out:
            self.bars.append(b)
            self.cum_val += b.value
            self.cum_vol += b.volume
        return out

    def apply(self, ev) -> None:
        if isinstance(ev, Trade):
            self.bb.on_trade(ev.ts, ev.price, ev.qty, ev.side)
            if ev.exec_strength is not None:
                self.strength = ev.exec_strength
            self.last_ts = max(self.last_ts or ev.ts, ev.ts)
        elif isinstance(ev, Book):
            if self.book is None or ev.ts >= self.book.ts:
                self.book = ev
                self.last_ts = max(self.last_ts or ev.ts, ev.ts)
        elif isinstance(ev, Status):
            (self.flags.add if ev.on else self.flags.discard)(ev.flag)

    def snapshot(self, t_end: datetime, acct: AccountView, market_flags: set[str]) -> Snapshot | None:
        if not self.bars:
            return None
        bars = list(self.bars)
        closes = [b.close for b in bars]
        px = closes[-1]
        mid = spr = imb = None
        bk = self.book if (self.book and self.book.ts <= t_end) else None
        if bk and bk.asks and bk.bids:
            a1, b1 = bk.asks[0][0], bk.bids[0][0]
            mid = (a1 + b1) / 2
            spr = int(round((a1 - b1) / tick_size(b1, self.asset)))
            sa, sb = sum(q for _, q in bk.asks[:5]), sum(q for _, q in bk.bids[:5])
            imb = (sb - sa) / (sa + sb) if (sa + sb) else None
        rets = [math.log(closes[i] / closes[i - 1]) for i in range(max(1, len(closes) - 30), len(closes))]
        rv = (statistics_std(rets) * math.sqrt(SESSION_MIN * 252) * 100) if len(rets) >= 10 else None
        trs = []
        for i in range(max(1, len(bars) - 14), len(bars)):
            pc = bars[i - 1].close
            trs.append(max(bars[i].high - bars[i].low, abs(bars[i].high - pc), abs(bars[i].low - pc)))
        atr = sum(trs) / len(trs) if len(trs) >= 5 else None
        ma = -1
        if len(closes) >= 20:
            ma = int(sum(closes[-5:]) / 5 > sum(closes[-20:]) / 20)
        vols = [b.volume for b in bars[-21:-1]]
        vr = bars[-1].volume / (sum(vols) / len(vols)) if len(vols) >= 10 and sum(vols) > 0 else None
        vwap = self.cum_val / self.cum_vol if self.cum_vol else None
        pos = acct.positions.get(self.code, {})
        qty = int(pos.get("qty", 0))
        return Snapshot(
            code=self.code, t=t_end.strftime("%H:%M"), px=px, mid=mid, spr_tk=spr, imb5=imb, cs=self.strength,
            vwap_d=_pct(px, vwap), r5=_pct(px, closes[-6]) if len(closes) > 5 else None,
            r30=_pct(px, closes[-31]) if len(closes) > 30 else None, ma=ma, vr=vr, rv=rv, atr=atr,
            chg=_pct(px, self.prev_close), up=(self.upper - px) / px * 100, dn=(px - self.lower) / px * 100,
            flags=sorted(self.flags | market_flags), pos=qty,
            ppnl=_pct(px, pos.get("avg")) if qty else None, dpnl=acct.day_pnl_pct, dd=acct.dd_pct,
            age=(t_end - self.last_ts).total_seconds() if self.last_ts else 1e9, n=len(bars))


def statistics_std(x: list[float]) -> float:
    m = sum(x) / len(x)
    return math.sqrt(sum((v - m) ** 2 for v in x) / (len(x) - 1)) if len(x) > 1 else 0.0


class StateEngine:
    """여러 종목의 상태를 하나의 시계로 진행시킨다."""

    def __init__(self, prev_close: dict[str, float], asset_type: str = "stock"):
        self.t = {c: TickerState(c, p, asset_type) for c, p in prev_close.items()}
        self.market_flags: set[str] = set()
        self.clock: datetime | None = None
        self.acct = AccountView()

    def on_event(self, ev) -> list[Snapshot]:
        """이벤트 1건 처리 → 이번에 닫힌 봉들의 스냅샷 목록(이벤트 반영 전 상태 기준)."""
        snaps = self.tick(ev.ts)
        if ev.code == MARKET and isinstance(ev, Status):
            (self.market_flags.add if ev.on else self.market_flags.discard)(ev.flag)
        elif ev.code in self.t:
            self.t[ev.code].apply(ev)
        return snaps

    def tick(self, now: datetime) -> list[Snapshot]:
        """시계를 now로 진행(뒤로 가지 않음). 이벤트가 없어도 1초마다 호출하면 봉이 제때 닫힌다."""
        if self.clock and now < self.clock:
            now = self.clock
        self.clock = now
        out = []
        for ts in self.t.values():
            for b in ts.close_bars(now):
                s = ts.snapshot(b.end, self.acct, self.market_flags)
                if s:
                    out.append(s)
        return out
