from datetime import datetime

import pytest

from kquant.broker.paper import PaperBroker
from kquant.config import load_config
from kquant.data import synthetic
from kquant.engine import Engine
from kquant.notifier import Notifier
from kquant.state import State


class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 14, 7, 30)

    def __call__(self):
        return self.t


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    p = tmp_path / "c.yaml"
    p.write_text(f"state_dir: {tmp_path}/var\nuniverse: {{tickers: ['AAA', 'BBB'], regime_proxy: 'AAA'}}\n", encoding="utf-8")
    cfg = load_config(p)
    data = {"AAA": synthetic(400, seed=11), "BBB": synthetic(400, seed=12)}
    prices = {t: float(df["Close"].iloc[-1]) for t, df in data.items()}
    clock = Clock()
    broker = PaperBroker(cfg["state_dir"], lambda t: (prices[t], 0.5), cfg["costs"], "etf", 10_000_000, clock=clock)
    eng = Engine(cfg, broker, State(cfg["state_dir"]), Notifier(), lambda t: data[t], clock=clock)
    return eng, prices, clock


def test_premarket_report_and_entry(env):
    eng, prices, clock = env
    msg = eng.premarket()
    assert "국면" in msg and "브레이커까지" in msg
    eng.st["regime"]["confirmed"] = "calm"
    eng.st["pending_entries"] = [{"ticker": "AAA", "strategy": "calm", "stop_distance": prices["AAA"] * 0.03,
                                  "reason": "test", "size_mult": 1.0, "signal_close": prices["AAA"]}]
    clock.t = datetime(2026, 12, 14, 9, 10)
    eng.entries()
    assert "AAA" in eng.b.get_balance().holdings
    assert eng.st["positions"]["AAA"]["stop"] < prices["AAA"]


def test_stop_sells_even_when_halted(env):
    eng, prices, clock = env
    eng.premarket()
    eng.st["regime"]["confirmed"] = "calm"
    eng.st["pending_entries"] = [{"ticker": "AAA", "strategy": "calm", "stop_distance": prices["AAA"] * 0.03,
                                  "reason": "t", "size_mult": 1.0, "signal_close": prices["AAA"]}]
    clock.t = datetime(2026, 12, 14, 9, 10)
    eng.entries()
    eng.st["halted"] = "수동 테스트"
    prices["AAA"] *= 0.95                     # 스톱(-3%) 이탈
    clock.t = datetime(2026, 12, 14, 11, 0)
    eng.monitor()
    assert "AAA" not in eng.b.get_balance().holdings


def test_drawdown_brake_halts_and_blocks_new_buys(env):
    eng, prices, clock = env
    eng.premarket()
    eng.st["peak_equity"] = 12_000_000        # 현재 1,000만 → 낙폭 16.7%
    clock.t = datetime(2026, 12, 14, 9, 30)
    eng.monitor()
    assert eng.st["halted"] and "최대 낙폭" in eng.st["halted"]
    eng.st["pending_entries"] = [{"ticker": "BBB", "strategy": "calm", "stop_distance": 100.0,
                                  "reason": "t", "size_mult": 1.0, "signal_close": prices["BBB"]}]
    eng.entries()
    assert "BBB" not in eng.b.get_balance().holdings
    assert any("비상정지" in m for m in eng.n.sent)


def test_stale_data_triggers_brake(env):
    eng, prices, clock = env
    eng.premarket()
    eng.st["regime"]["confirmed"] = "calm"
    eng.st["pending_entries"] = [{"ticker": "AAA", "strategy": "calm", "stop_distance": prices["AAA"] * 0.03,
                                  "reason": "t", "size_mult": 1.0, "signal_close": prices["AAA"]}]
    eng.b.clock = lambda: datetime(2026, 12, 14, 9, 0)   # 시세 시각이 10분 전
    clock.t = datetime(2026, 12, 14, 9, 10)
    eng.entries()
    assert eng.st["halted"] and "오래됨" in eng.st["halted"]


def test_freefall_blocks_entries(env, monkeypatch):
    import kquant.engine as E
    real = E.classify

    def forced(df, th, emergency=False):
        t = real(df, th)
        t["regime"] = "freefall"
        return t
    monkeypatch.setattr(E, "classify", forced)
    eng, prices, clock = env
    eng.premarket()
    assert eng.st["regime"]["confirmed"] == "freefall"
    assert eng.st["pending_entries"] == []
