"""장중(분봉) 계층 테스트: 봉 집계·인과성·스냅샷 크기·KIS 파서·스키마·게이트·사이징·보정·러너·복기."""
from datetime import datetime, timedelta

import pytest

from kquant.config import ConfigError, load_config, validate
from kquant.notifier import Notifier
from kquant.realtime import kis_ws
from kquant.realtime.bars import BarBuilder
from kquant.realtime.brier import brier, label
from kquant.realtime.events import Book, Status, Trade, from_json, to_json
from kquant.realtime.llm_judge import HaikuJudge, merge
from kquant.realtime.loop import IntradayRunner, synthetic_events
from kquant.realtime.schema import DECISION_SCHEMA, Decision, entry_gate, escalation, size_qty, validate as vschema
from kquant.realtime.scorer import PlattCalibrator
from kquant.realtime.state_engine import MAX_SNAPSHOT_CHARS, StateEngine
from kquant.state import State

D = datetime(2026, 12, 14)


def T(hms):
    h, m, s = map(int, hms.split(":"))
    return D.replace(hour=h, minute=m, second=s)


@pytest.fixture
def cfg(tmp_path):
    c = load_config("/dev/null")
    c["state_dir"] = str(tmp_path)
    return c


# ── 봉 집계 ─────────────────────────────────────────
def test_bar_aggregation_and_out_of_order():
    bb = BarBuilder("A")
    assert bb.on_trade(T("09:00:05"), 100, 10, 1) == []
    bb.on_trade(T("09:00:30"), 105, 5, -1)
    assert bb.on_trade(T("09:00:20"), 1, 1) == [] and bb.dropped == 1      # 시각 역행 → 버림
    closed = bb.on_trade(T("09:01:00"), 103, 1)
    assert len(closed) == 1
    b = closed[0]
    assert (b.open, b.high, b.low, b.close, b.volume, b.buy_vol, b.sell_vol) == (100, 105, 100, 105, 15, 10, 5)
    assert b.end == T("09:01:00")


def test_late_trade_for_closed_bar_is_dropped():
    bb = BarBuilder("A")
    bb.on_trade(T("09:00:10"), 100, 1)
    assert len(bb.advance(T("09:01:02"))) == 1
    bb.last_ts = None   # 다른 종목 시계로 닫힌 경우를 흉내
    bb.on_trade(T("09:00:59"), 999, 1)
    assert bb.dropped == 1 and bb.cur is None


# ── 상태 엔진: 인과성·크기 ───────────────────────────
def _feed(eng, n_min=40, start="09:00", step=10.0):
    out = []
    t0 = datetime.strptime(start, "%H:%M").replace(year=D.year, month=D.month, day=D.day)
    for i in range(n_min * 6):
        t = t0 + timedelta(seconds=10 * i)
        out += eng.on_event(Trade("A", t, 30_000 + step * (i // 6), 10, 0, 120.0, 1))
    return out


def test_snapshot_is_causal_event_applied_after_close():
    eng = StateEngine({"A": 30_000}, "etf")
    _feed(eng, n_min=2)
    # 09:02:00 체결(가격 급등)이 09:01 봉 스냅샷에 들어가면 안 된다
    snaps = eng.on_event(Trade("A", T("09:02:00"), 40_000, 10))
    assert len(snaps) == 1 and snaps[0].t == "09:02" and snaps[0].px < 40_000


def test_future_book_not_used_and_snapshot_fields():
    eng = StateEngine({"A": 30_000}, "etf")
    _feed(eng, n_min=35)
    eng.on_event(Book("A", T("09:34:55"), [(30_355, 100), (30_360, 100)], [(30_350, 300), (30_345, 300)]))
    s = eng.tick(T("09:36:00"))[0]
    assert s.spr_tk == 1 and s.imb5 == pytest.approx(0.5) and s.ma == 1 and s.r30 > 0
    assert s.up == pytest.approx((39_000 - s.px) / s.px * 100)     # 상한가 = 30,000×1.3 (ETF 5원 단위)
    # 스냅샷 시점 이후 호가는 반영 금지
    ts = eng.t["A"]
    ts.book = Book("A", T("09:59:00"), [(1, 1)], [(1, 1)])
    s2 = ts.snapshot(T("09:36:00"), eng.acct, set())
    assert s2.mid is None


def test_snapshot_budget_400_tokens():
    eng = StateEngine({"A": 30_000}, "etf")
    for f in ["VI", "HALT", "WARN:투자경고", "DISCLOSURE:" + "가" * 300, "CB", "SIDECAR"]:
        eng.on_event(Status("A", T("09:00:00"), f))
    _feed(eng, n_min=35)
    s = eng.tick(T("09:36:00"))[0]
    assert len(s.compact()) <= MAX_SNAPSHOT_CHARS


# ── KIS 파서 ───────────────────────────────────────
def _trade_payload(code="069500", hms="091501", price="35000", qty="12", side="1"):
    f = ["0"] * kis_ws.T_NFIELDS
    f[kis_ws.T_CODE], f[kis_ws.T_TIME], f[kis_ws.T_PRICE], f[kis_ws.T_QTY] = code, hms, price, qty
    f[kis_ws.T_CUM], f[kis_ws.T_STRENGTH], f[kis_ws.T_SIDE] = "1000", "123.4", side
    return "^".join(f)


def test_kis_parse_trade_book_and_control():
    kind, evs = kis_ws.parse_message(f"0|H0STCNT0|001|{_trade_payload()}", D.date())
    assert kind == "data" and evs[0].price == 35000 and evs[0].side == 1 and evs[0].ts == T("09:15:01")
    two = _trade_payload() + "^" + _trade_payload(hms="091502", side="5")
    assert [e.side for e in kis_ws.parse_message(f"0|H0STCNT0|002|{two}", D.date())[1]] == [1, -1]
    f = ["0"] * kis_ws.B_NFIELDS
    f[0], f[1] = "069500", "091501"
    for i in range(10):
        f[kis_ws.B_ASK0 + i], f[kis_ws.B_BID0 + i] = str(35005 + 5 * i), str(35000 - 5 * i)
        f[kis_ws.B_ASKQ0 + i], f[kis_ws.B_BIDQ0 + i] = "10", "20"
    kind, bk = kis_ws.parse_message("0|H0STASP0|001|" + "^".join(f), D.date())
    assert kind == "data" and bk[0].asks[0] == (35005, 10) and bk[0].bids[0] == (35000, 20)
    assert kis_ws.parse_message('{"header":{"tr_id":"PINGPONG"}}', D.date())[0] == "pingpong"
    assert kis_ws.parse_message("1|H0STCNI0|001|xx", D.date())[0] == "skip"
    assert kis_ws.parse_message("0|H0STCNT0|001|1^2^3", D.date())[0] == "skip"          # 필드 부족
    assert kis_ws.parse_message(f"0|H0STCNT0|001|{_trade_payload(price='-1')}", D.date())[0] == "skip"


def test_event_json_roundtrip():
    for ev in (Trade("A", T("09:00:01"), 1.0, 2), Book("A", T("09:00:01"), [(2.0, 1)], [(1.0, 1)]),
               Status("MARKET", T("09:00:01"), "CB")):
        assert from_json(to_json(ev)) == ev


# ── 스키마·게이트·사이징·에스컬레이션 ───────────────
def _dec(**k):
    base = dict(code="A", t="10:00", regime="calm", direction="long", flow_alert=False, setup_quality=2,
                confidence=0.85, risk_state="safe", calibrated=True)
    base.update(k)
    return Decision(**base)


def test_schema_validate():
    good = {"regime": "calm", "direction": "long", "flow_alert": False, "setup_quality": 3, "confidence": 0.7,
            "risk_state": "safe", "rationale": "x"}
    assert vschema(good) == []
    assert vschema({**good, "size": 100})                        # 추가 필드 금지
    assert vschema({**good, "direction": "short"})               # 공매도 없음
    assert vschema({**good, "confidence": 1.2})
    assert vschema({**good, "setup_quality": True})              # bool은 정수 아님
    assert DECISION_SCHEMA["additionalProperties"] is False


def test_entry_gate(cfg):
    rt = cfg["realtime"]
    assert entry_gate(_dec(), rt) == []
    assert entry_gate(_dec(confidence=0.80), rt)                 # 초과여야 함
    assert entry_gate(_dec(setup_quality=1), rt)
    assert entry_gate(_dec(flow_alert=True), rt)
    assert entry_gate(_dec(risk_state="near_limit"), rt)
    assert entry_gate(_dec(direction="neutral"), rt)
    assert entry_gate(_dec(regime="freefall"), rt)
    assert any("미보정" in w for w in entry_gate(_dec(calibrated=False), rt))


def test_size_qty_min_of_caps(cfg):
    r, rt = cfg["risk"], cfg["realtime"]
    # 켈리: p=0.6,b=1.5 → f*=0.333, ×1/4=8.3% 위험 → 1% 리스크·20% 비중 중 작은 값이 묶음
    q, k = size_qty(10_000_000, 10_000_000, 10_000, 9_900, 0.6, 1.5, r, rt, True)
    assert k == "weight" and q == 200          # 1%위험=1000주지만 비중 20%=200주가 더 작음
    q, k = size_qty(10_000_000, 10_000_000, 10_000, 9_000, 0.6, 1.5, r, rt, True)
    assert k == "risk" and q == 100            # 스톱 1,000원 → 1% = 100주
    q, k = size_qty(10_000_000, 10_000_000, 10_000, 9_000, 0.35, 1.5, r, rt, True)
    assert k == "kelly" and q == 0             # 켈리 음수 → 0주
    q, k = size_qty(10_000_000, 10_000_000, 10_000, 9_000, 0.99, 1.5, r, rt, False)
    assert k == "fixed" and q == 50            # 미보정 → 고정 0.5%


def test_escalation(cfg):
    rt = cfg["realtime"]
    assert escalation(_dec(regime="freefall"), set(), False, rt)
    assert escalation(_dec(), {"SIDECAR"}, False, rt)
    assert escalation(_dec(confidence=0.5), set(), True, rt)
    assert escalation(_dec(direction="neutral", confidence=0.3), set(), False, rt) is None


# ── 보정·복기 ──────────────────────────────────────
def test_platt_calibrator(tmp_path):
    import random
    rng = random.Random(0)
    raws = [rng.uniform(-3, 3) for _ in range(3000)]
    ys = [int(rng.random() < 1 / (1 + 2.718281828 ** -(2 * x - 0.5))) for x in raws]   # 참값 a=2, b=-0.5
    cal = PlattCalibrator(tmp_path / "c.json", min_samples=200)
    assert not cal.fit(raws[:100], ys[:100]) and not cal.fitted
    assert cal.fit(raws, ys) and cal.fitted
    assert cal.a == pytest.approx(2, abs=0.25) and cal.b == pytest.approx(-0.5, abs=0.2)
    assert PlattCalibrator(tmp_path / "c.json").fitted        # 저장·재로딩


def test_label_and_brier():
    preds = [{"code": "A", "t": "10:00", "px": 100.0, "p": 0.9}, {"code": "A", "t": "10:01", "px": 100.0, "p": 0.2},
             {"code": "A", "t": "15:00", "px": 100.0, "p": 0.5}]
    rows = label(preds, {"A": {"10:30": 101.0, "10:31": 100.1}}, 30, 0.25)
    assert [r["y"] for r in rows] == [1, 0]                     # 15:30 봉 없음 → 라벨 안 함
    assert brier(rows) == pytest.approx(((0.9 - 1) ** 2 + 0.2 ** 2) / 2)


# ── LLM 심사기(가짜 클라이언트) ──────────────────────
class _Blk:
    def __init__(self, text):
        self.type, self.text = "text", text


class _Resp:
    def __init__(self, text, stop="end_turn"):
        self.content, self.stop_reason = [_Blk(text)], stop


class _Client:
    def __init__(self, resp=None, exc=None):
        self.resp, self.exc, self.kw = resp, exc, None
        self.messages = self

    def create(self, **kw):
        self.kw = kw
        if self.exc:
            raise self.exc
        return self.resp


def _snap():
    eng = StateEngine({"A": 30_000}, "etf")
    _feed(eng, n_min=35)
    return eng.tick(T("09:36:00"))[0]


def test_llm_merge_only_more_conservative():
    d = merge(_dec(), {"regime": "calm", "direction": "long", "flow_alert": False, "setup_quality": 3,
                       "confidence": 0.99, "risk_state": "safe", "rationale": "ok"})
    assert d.confidence == 0.85 and d.setup_quality == 2 and d.source == "code+llm"
    d = merge(_dec(), {"regime": "freefall", "direction": "neutral", "flow_alert": True, "setup_quality": 0,
                       "confidence": 0.1, "risk_state": "reduce", "rationale": "no"})
    assert d.direction == "neutral" and d.flow_alert and d.regime == "calm" and d.risk_state == "safe"


def test_llm_judge_fallbacks(cfg):
    import anthropic
    import httpx2
    good = ('{"regime":"calm","direction":"long","flow_alert":false,"setup_quality":2,"confidence":0.7,'
            '"risk_state":"safe","rationale":"x"}')
    c = _Client(_Resp(good))
    j = HaikuJudge(cfg["realtime"], client=c)
    assert j.review(_snap(), _dec()).confidence == 0.7
    assert c.kw["model"] == "claude-haiku-5-5" and c.kw["output_config"]["format"]["type"] == "json_schema"
    req = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    for client in (_Client(exc=anthropic.APITimeoutError(request=req)), _Client(_Resp(good, "refusal")),
                   _Client(_Resp('{"direction":"long"}')), _Client(_Resp("not json"))):
        assert HaikuJudge(cfg["realtime"], client=client).review(_snap(), _dec()) == _dec()


# ── 러너 통합 ──────────────────────────────────────
def _runner(cfg, **rt):
    from kquant.broker.paper import PaperBroker
    cfg["realtime"].update(rt)
    ref = [None]

    def price_fn(c):
        ts = ref[0].eng.t[c]
        last = ts.bb.cur.close if ts.bb.cur else (ts.bars[-1].close if ts.bars else ts.prev_close)
        return last, 0.0
    b = PaperBroker(cfg["state_dir"], price_fn, cfg["costs"], "etf", 10_000_000, clock=lambda: ref[0].eng.clock)
    r = IntradayRunner(cfg, b, State(cfg["state_dir"]), Notifier(), {"A": 30_000.0, "B": 30_000.0})
    ref[0] = r
    return r, b


def _journal(cfg):
    from pathlib import Path
    f = Path(cfg["state_dir"]) / "journal.csv"
    return f.read_text(encoding="utf-8") if f.exists() else ""


def test_runner_shadow_mode_never_buys(cfg):
    r, _ = _runner(cfg)
    r.on_events(synthetic_events({"A": 30_000.0, "B": 30_000.0}, D, drift=0.00001))
    assert "BUY" not in _journal(cfg)
    assert r.log.read("pred", D.date().isoformat())             # 예측은 기록됨


def test_runner_trades_and_flattens_when_calibration_bypassed(cfg):
    r, b = _runner(cfg, require_calibration=False)
    r.on_events(synthetic_events({"A": 30_000.0, "B": 30_000.0}, D, drift=0.00001))
    j = _journal(cfg)
    assert "BUY" in j and "SELL" in j
    assert r.st["intraday"] == {} and b.get_balance().holdings == {}   # 당일 청산(오버나잇 없음)


def test_runner_vi_blocks_entry(cfg):
    r, _ = _runner(cfg, require_calibration=False, tickers=["A"])
    evs = [Status("A", T("09:00:00"), "VI")] + list(synthetic_events({"A": 30_000.0}, D, drift=0.00001))
    r.on_events(evs)
    assert "BUY" not in _journal(cfg)


def test_runner_market_circuit_breaker_pauses(cfg):
    r, _ = _runner(cfg, require_calibration=False)
    evs = list(synthetic_events({"A": 30_000.0, "B": 30_000.0}, D, end="09:20", drift=0.00001))
    r.on_events(evs + [Status("MARKET", T("09:20:30"), "CB")])
    r.on_events(synthetic_events({"A": 30_000.0, "B": 30_000.0}, D, start="09:21", drift=0.00001))
    assert r.paused and "BUY" not in _journal(cfg)
    assert r.log.read("esc", D.date().isoformat())


def test_runner_brakes_on_daily_loss(cfg):
    r, b = _runner(cfg, require_calibration=False)
    r.st["day_start"] = {"date": D.date().isoformat(), "equity": 11_000_000}   # 이미 -9% → 일손실 한도 초과
    r.on_events(synthetic_events({"A": 30_000.0}, D, end="09:40", drift=0.00001))
    assert r.st["halted"] and "BUY" not in _journal(cfg)


def test_config_rejects_uncalibrated_outside_paper(cfg):
    cfg["mode"] = "kis_mock"
    cfg["realtime"]["require_calibration"] = False
    with pytest.raises(ConfigError):
        validate(cfg)


def test_reconcile_drops_unfilled_buy(cfg):
    r, b = _runner(cfg)
    r.st["intraday"]["A"] = {"qty": 10, "entry": 30_000, "stop": 29_000, "t": "09:30"}
    r.st["open_orders"] = [{"order_id": "X", "org_no": "", "ticker": "A", "side": "buy"}]
    r._reconcile(b.get_balance(), "09:31")
    assert "A" in r.st["intraday"]
    r._reconcile(b.get_balance(), "09:32")
    assert "A" not in r.st["intraday"] and r.st["open_orders"] == []


def test_daily_engine_monitor_ignores_intraday_positions(cfg):
    from kquant.engine import Engine
    r, b = _runner(cfg, require_calibration=False)
    r.on_events(synthetic_events({"A": 30_000.0}, D, end="10:30", drift=0.00002))
    assert r.st["intraday"], "데모 추세에서 장중 진입이 있어야 함"
    eng = Engine(cfg, b, r.st, Notifier(), lambda t: None, clock=lambda: r.eng.clock)
    eng.monitor()
    assert not any("봇이 모르는" in m for m in eng.n.sent)
