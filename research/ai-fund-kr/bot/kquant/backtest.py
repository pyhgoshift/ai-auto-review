"""일봉 백테스트 + 워크포워드 검증.

체결 가정(보수적)
- 신호는 i일 종가로 판단, 주문은 i+1일 시가 + 슬리피지 틱
- 스톱: i+1일 저가가 스톱 이하이면 min(시가, 스톱) - 슬리피지 틱에 청산(갭 하락 반영)
- 비용: 매수·매도 위탁수수료 + 매도 시 증권거래세(주식만, ETF 면제)
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import strategies as S
from .regime import classify
from .risk import size_position
from .ticks import add_ticks


@dataclass
class Result:
    equity: pd.Series
    trades: pd.DataFrame

    def metrics(self) -> dict:
        return metrics(self.equity, self.trades)


def metrics(eq: pd.Series, trades: pd.DataFrame | None = None) -> dict:
    eq = eq.dropna()
    if len(eq) < 2:
        return {}
    r = eq.pct_change().dropna()
    years = max((eq.index[-1] - eq.index[0]).days / 365.25, 1e-9)
    cagr = (eq.iloc[-1] / eq.iloc[0]) ** (1 / years) - 1
    sd = r.std() * math.sqrt(252)
    down = r[r < 0].std() * math.sqrt(252)
    mdd = (1 - eq / eq.cummax()).max()
    out = {"CAGR%": cagr * 100, "Vol%": sd * 100, "Sharpe": (r.mean() * 252 / sd) if sd > 0 else 0.0,
           "Sortino": (r.mean() * 252 / down) if down and down > 0 else 0.0, "MDD%": mdd * 100}
    if trades is not None:
        out.update({"Trades": len(trades), "WinRate%": (trades["pnl"] > 0).mean() * 100 if len(trades) else 0.0})
    return out


def simulate(data: dict[str, pd.DataFrame], proxy: pd.DataFrame, cfg: dict, start=None, end=None,
             params: dict | None = None, initial: float = 10_000_000) -> Result:
    p = {k: {**v, **(params or {}).get(k, {})} for k, v in cfg["strategies"].items()}
    strats, r, c = S.build(p), cfg["risk"], cfg["costs"]
    asset = cfg["universe"]["asset_type"]
    tax = (c["sell_tax_pct_etf"] if asset == "etf" else c["sell_tax_pct_stock"]) / 100
    fee, slip = c["commission_pct"] / 100, int(c["slippage_ticks"])
    reg = classify(proxy, cfg["regime"])["regime"]
    ind = {t: S.Strategy.indicators(df) for t, df in data.items()}
    dates = proxy.index
    if start:
        dates = dates[dates >= pd.Timestamp(start)]
    if end:
        dates = dates[dates <= pd.Timestamp(end)]
    cash, pos, eq_rows, trades, pending = initial, {}, [], [], {"buy": [], "sell": []}
    peak = initial

    def px(t, d, col):
        df = ind[t]
        return float(df.at[d, col]) if d in df.index else float("nan")

    for d in dates:
        # 1) 전일 신호 집행 (시가)
        for t in pending["sell"]:
            if t in pos and not math.isnan(px(t, d, "Open")):
                pr = add_ticks(px(t, d, "Open"), -slip, asset)
                q = pos.pop(t)
                cash += q["qty"] * pr * (1 - fee - tax)
                trades.append({"ticker": t, "exit": d, "pnl": q["qty"] * (pr * (1 - fee - tax) - q["cost"]), "why": "strategy"})
        equity_open = cash + sum(q["qty"] * (px(t, d, "Open") if not math.isnan(px(t, d, "Open")) else q["last"]) for t, q in pos.items())
        for sig in pending["buy"]:
            t = sig["ticker"]
            o = px(t, d, "Open")
            if t in pos or math.isnan(o) or len(pos) >= r["max_positions"]:
                continue
            pr = add_ticks(o, slip, asset)
            stop = pr - sig["dist"]
            qty = size_position(equity_open, cash, pr, stop, r, sig["mult"])
            if qty <= 0:
                continue
            cash -= qty * pr * (1 + fee)
            pos[t] = {"qty": qty, "cost": pr * (1 + fee), "stop": stop, "high": pr, "held": 0,
                      "strategy": sig["strategy"], "last": pr}
        pending = {"buy": [], "sell": []}
        # 2) 장중 스톱
        for t in list(pos):
            q = pos[t]
            lo, o = px(t, d, "Low"), px(t, d, "Open")
            if not math.isnan(lo) and lo <= q["stop"]:
                pr = add_ticks(min(o, q["stop"]), -slip, asset)
                cash += q["qty"] * pr * (1 - fee - tax)
                trades.append({"ticker": t, "exit": d, "pnl": q["qty"] * (pr * (1 - fee - tax) - q["cost"]), "why": "stop"})
                pos.pop(t)
        # 3) 종가 평가 + 브레이커(낙폭 도달 시 전량 청산 후 이후 매매 중지 = 수동 재개 전 정지 가정)
        for t, q in pos.items():
            cl = px(t, d, "Close")
            if not math.isnan(cl):
                q["last"] = cl
        equity = cash + sum(q["qty"] * q["last"] for q in pos.values())
        peak = max(peak, equity)
        eq_rows.append((d, equity))
        if (1 - equity / peak) * 100 >= r["max_drawdown_pct"]:
            for t, q in list(pos.items()):
                cash += q["qty"] * q["last"] * (1 - fee - tax)
                trades.append({"ticker": t, "exit": d, "pnl": q["qty"] * (q["last"] * (1 - fee - tax) - q["cost"]), "why": "brake"})
            pos.clear()
            eq_rows += [(dd, cash) for dd in dates[dates > d]]
            break
        # 4) 종가 신호 → 다음날 집행
        regime = reg.get(d, "ranging")
        for t, q in pos.items():
            df = ind[t]
            if d not in df.index:
                continue
            i = df.index.get_loc(d)
            q["high"], q["held"] = max(q["high"], q["last"]), q["held"] + 1
            meta = {"highest_close": q["high"], "bars_held": q["held"], "stop": q["stop"]}
            st = strats[q["strategy"]]
            new = st.trail(df, i, meta)
            if new and new > q["stop"]:
                q["stop"] = new
            if st.exit(df, i, meta):
                pending["sell"].append(t)
        strat = strats[regime]
        if strat.allows_entry:
            for t, df in ind.items():
                if t in pos or d not in df.index:
                    continue
                i = df.index.get_loc(d)
                if df["value20"].iloc[i] < cfg["universe"]["min_avg_value_krw"]:
                    continue
                e = strat.entry(df, i)
                if e:
                    pending["buy"].append({"ticker": t, "dist": e.stop_distance, "mult": e.size_mult, "strategy": regime})
    eq = pd.Series(dict(eq_rows)).sort_index()
    return Result(eq, pd.DataFrame(trades))


DEFAULT_GRID = {"calm.breakout": [20, 40, 60], "calm.trail_mult": [2.5, 3.5], "ranging.rsi_entry": [5.0, 10.0]}


def _grid(grid: dict):
    keys = list(grid)
    for vals in itertools.product(*grid.values()):
        p: dict = {}
        for k, v in zip(keys, vals):
            s, name = k.split(".")
            p.setdefault(s, {})[name] = v
            if s == "calm" and name in ("breakout", "trail_mult"):
                p.setdefault("nervous", {})[name] = v   # 긴장 국면도 같은 추세 파라미터 공유
        yield p


def walk_forward(data, proxy, cfg, grid: dict | None = None) -> dict:
    b = cfg["backtest"]
    grid = grid or DEFAULT_GRID
    idx = proxy.index[proxy.index >= pd.Timestamp(b["start"])]
    if len(idx) < 252 * (b["train_years"] + b["test_years"] + b["holdout_years"]):
        raise ValueError("데이터 기간이 학습+시험+숨김 구간보다 짧습니다.")
    hold_start = idx[-1] - pd.DateOffset(years=b["holdout_years"])
    folds, oos, oos_trades, cur = [], [], [], idx[0]
    while True:
        tr_end = cur + pd.DateOffset(years=b["train_years"])
        te_end = min(tr_end + pd.DateOffset(years=b["test_years"]), hold_start)
        if tr_end >= hold_start:
            break
        best = max(_grid(grid), key=lambda p: metrics(simulate(data, proxy, cfg, cur, tr_end, p).equity).get("Sharpe", -9))
        res = simulate(data, proxy, cfg, cur, te_end, best)
        seg = res.equity[res.equity.index > tr_end]
        if len(res.trades):
            oos_trades.append(res.trades[res.trades["exit"] > tr_end])
        oos.append(seg.pct_change().fillna(seg.iloc[0] / res.equity[res.equity.index <= tr_end].iloc[-1] - 1))
        folds.append({"train": f"{cur:%Y-%m}~{tr_end:%Y-%m}", "test": f"{tr_end:%Y-%m}~{te_end:%Y-%m}",
                      "params": best, **{k: round(v, 2) for k, v in metrics(seg).items() if k in ("CAGR%", "Sharpe", "MDD%")}})
        cur = cur + pd.DateOffset(years=b["test_years"])
    oos_eq = (1 + pd.concat(oos)).cumprod() * 10_000_000
    last = folds[-1]["params"]
    hold = simulate(data, proxy, cfg, hold_start - pd.DateOffset(years=b["train_years"]), None, last)
    hold_eq = hold.equity[hold.equity.index >= hold_start]
    bench = proxy["Close"][proxy.index >= oos_eq.index[0]]
    tr_all = pd.concat(oos_trades) if oos_trades else pd.DataFrame(columns=["pnl"])
    hold_tr = hold.trades[hold.trades["exit"] >= hold_start] if len(hold.trades) else pd.DataFrame(columns=["pnl"])
    m_oos, m_hold, m_bench = metrics(oos_eq, tr_all), metrics(hold_eq, hold_tr), metrics(bench)
    passed = (m_oos.get("Trades", 0) >= 30 and m_oos.get("Sharpe", 0) >= b["pass_sharpe"] and m_oos.get("MDD%", 100) <= b["pass_max_dd_pct"]
              and m_oos.get("Sharpe", 0) > m_bench.get("Sharpe", 0))
    return {"folds": folds, "oos": m_oos, "holdout": m_hold, "benchmark": m_bench, "passed": passed,
            "holdout_params": last, "oos_equity": oos_eq}


def format_report(wf: dict) -> str:
    f = lambda m: " | ".join(f"{k} {v:.2f}" for k, v in m.items())  # noqa: E731
    lines = ["# 워크포워드 결과", "", "| 학습 | 시험 | 선택 파라미터 | CAGR% | Sharpe | MDD% |", "|---|---|---|---|---|---|"]
    for x in wf["folds"]:
        lines.append(f"| {x['train']} | {x['test']} | {x['params']} | {x.get('CAGR%', 0)} | {x.get('Sharpe', 0)} | {x.get('MDD%', 0)} |")
    lines += ["", f"- 표본 외(OOS) 합산: {f(wf['oos'])}", f"- 숨김 구간(holdout): {f(wf['holdout'])}",
              f"- 벤치마크(지수 ETF 보유): {f(wf['benchmark'])}",
              "- 합격 조건: 거래 30회 이상, Sharpe ≥ 기준, MDD ≤ 기준, 벤치마크보다 높은 Sharpe",
              f"- 판정: **{'합격' if wf['passed'] else '불합격 → 매매 대상에서 제외하고 개선안 검토'}**"]
    return "\n".join(lines)
