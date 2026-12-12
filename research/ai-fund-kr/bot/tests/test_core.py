from datetime import datetime

import pandas as pd
import pytest

from kquant import strategies as S
from kquant.config import load_config
from kquant.data import synthetic
from kquant.regime import classify
from kquant.risk import OrderIntent, Snapshot, pre_order_check, size_position
from kquant.ticks import add_ticks, tick_size


@pytest.fixture
def cfg(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text(f"state_dir: {tmp_path}/var\n", encoding="utf-8")
    return load_config(p)


def test_tick_sizes():
    assert tick_size(1_990) == 1 and tick_size(4_990) == 5 and tick_size(19_990) == 10
    assert tick_size(49_950) == 50 and tick_size(199_900) == 100 and tick_size(600_000) == 1_000
    assert tick_size(35_000, "etf") == 5 and tick_size(1_500, "etf") == 1
    assert add_ticks(19_990, 1) == 20_000 and add_ticks(20_000, -1) == 19_990
    assert add_ticks(35_002, 1, "etf") == 35_010


def snap(**kw):
    base = dict(now=datetime(2026, 12, 14, 10, 0), equity=10_000_000, peak_equity=10_000_000,
                day_start_equity=10_000_000, quote_time=datetime(2026, 12, 14, 9, 59, 50))
    base.update(kw)
    return Snapshot(**base)


def test_risk_ok_and_fails(cfg):
    r = cfg["risk"]
    ok = OrderIntent("069500", "buy", 30, 35_000, 33_500)   # 리스크 45,000원 = 0.45%
    assert pre_order_check(ok, snap(), r) == []
    assert any("스톱" in f for f in pre_order_check(OrderIntent("069500", "buy", 30, 35_000, None), snap(), r))
    assert any("최대 낙폭" in f for f in pre_order_check(ok, snap(equity=8_400_000), r))
    assert any("당일 손실" in f for f in pre_order_check(ok, snap(equity=9_650_000, peak_equity=9_700_000, day_start_equity=9_960_000), r))
    assert any("오래됨" in f for f in pre_order_check(ok, snap(quote_time=datetime(2026, 12, 14, 9, 50)), r))
    assert any("허용 시간" in f for f in pre_order_check(ok, snap(now=datetime(2026, 12, 14, 15, 25)), r))
    assert any("거래당 리스크" in f for f in pre_order_check(OrderIntent("069500", "buy", 60, 35_000, 33_000), snap(), r))
    assert any("매매 금지" in f for f in pre_order_check(ok, snap(blocked={"069500": "투자경고"}), r))
    assert any("등락률" in f for f in pre_order_check(ok, snap(change_pct=27.0), r))
    assert any("비중" in f for f in pre_order_check(OrderIntent("069500", "buy", 70, 35_000, 34_900), snap(), r))
    # 정지 상태여도 매도(손절)는 허용
    assert pre_order_check(OrderIntent("069500", "sell", 30, 34_000), snap(halted="test", equity=8_000_000), r) == []


def test_sizing_respects_caps(cfg):
    r = cfg["risk"]
    q = size_position(10_000_000, 10_000_000, 35_000, 34_000, r)   # 리스크 기준 50주, 비중 20% 기준 57주
    assert q == 50
    assert size_position(10_000_000, 10_000_000, 35_000, 34_990, r) == 57   # 비중 상한
    assert size_position(10_000_000, 100_000, 35_000, 34_000, r) == 2      # 현금 상한
    assert size_position(10_000_000, 1e7, 35_000, 36_000, r) == 0


def test_regime_confirmation_and_emergency(cfg):
    th = cfg["regime"]
    df = synthetic(400, seed=3)
    t = classify(df, th)
    assert set(t["regime"]) <= {"calm", "ranging", "nervous", "freefall"}
    # 확정 국면은 원시 국면이 3일 연속일 때만 바뀐다(급락 비상전환 제외)
    for i in range(3, len(t)):
        if t["regime"].iloc[i] != t["regime"].iloc[i - 1] and t["ret1"].iloc[i] > -th["emergency_ret"]:
            assert len(set(t["raw"].iloc[i - 2:i + 1])) == 1
    crash = df.copy()
    crash.iloc[-1, crash.columns.get_loc("Close")] = crash["Close"].iloc[-2] * 0.93
    assert classify(crash, th)["regime"].iloc[-1] == "freefall"


def test_strategies_no_lookahead():
    df = synthetic(300, seed=5)
    ind = S.Strategy.indicators(df)
    i = 250
    a = S.build({})["calm"].entry(ind, i)
    ind2 = S.Strategy.indicators(df.iloc[: i + 1])     # 미래 데이터를 잘라도 같은 판단이어야 함
    b = S.build({})["calm"].entry(ind2, i)
    assert (a is None) == (b is None)
    assert S.build({})["freefall"].entry(ind, i) is None
