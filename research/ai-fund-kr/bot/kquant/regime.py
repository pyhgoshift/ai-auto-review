"""시장 국면 판정: calm(평온) / ranging(박스권) / nervous(긴장) / freefall(급락)."""
from __future__ import annotations

import pandas as pd

from .indicators import drawdown_from_high, realized_vol, sma

REGIMES = ("calm", "ranging", "nervous", "freefall")
KOR = {"calm": "평온", "ranging": "박스권", "nervous": "긴장", "freefall": "급락"}


def features(df: pd.DataFrame) -> pd.DataFrame:
    c = df["Close"]
    return pd.DataFrame({
        "close": c,
        "ma20": sma(c, 20),
        "ma60": sma(c, 60),
        "vol20": realized_vol(c, 20),
        "dd60": drawdown_from_high(c, 60),
        "ret1": c.pct_change() * 100,
    })


def classify_row(f: pd.Series, th: dict) -> tuple[str, str]:
    """일봉 1개의 지표로 원시 국면과 이유를 돌려준다."""
    if f.isna()[["ma20", "ma60", "vol20"]].any():
        return "ranging", "지표 계산 기간 부족"
    if f.ret1 <= -th["freefall_ret"]:
        return "freefall", f"당일 {f.ret1:.1f}% 급락"
    if f.dd60 >= th["freefall_dd"]:
        return "freefall", f"60일 고점 대비 -{f.dd60:.1f}%"
    if f.vol20 >= th["vol_high"] and f.close < f.ma60:
        return "freefall", f"변동성 {f.vol20:.0f}% + 60일선 하회"
    if f.vol20 >= th["vol_mid"] or f.dd60 >= th["nervous_dd"]:
        return "nervous", f"변동성 {f.vol20:.0f}%, 고점 대비 -{f.dd60:.1f}%"
    if f.close > f.ma20 > f.ma60:
        return "calm", f"종가>20일선>60일선, 변동성 {f.vol20:.0f}%"
    return "ranging", f"이평선 혼조, 변동성 {f.vol20:.0f}%"


def classify(df: pd.DataFrame, th: dict, emergency: bool = False) -> pd.DataFrame:
    """전체 기간의 원시 국면과 확정 국면을 계산한다.

    확정 규칙: 같은 원시 국면이 confirm_days 연속이면 확정 국면 변경.
    예외: 하루 하락률이 emergency_ret 이상이면(또는 emergency=True, 서킷브레이커·사이드카) 즉시 급락 확정.
    """
    f = features(df)
    raw, why = zip(*(classify_row(r, th) for _, r in f.iterrows())) if len(f) else ((), ())
    n = int(th.get("confirm_days", 3))
    confirmed, cur, streak, prev = [], "ranging", 0, None
    for i, r in enumerate(raw):
        streak = streak + 1 if r == prev else 1
        prev = r
        if f["ret1"].iloc[i] <= -th["emergency_ret"] or (emergency and i == len(raw) - 1):
            cur = "freefall"
        elif streak >= n:
            cur = r
        confirmed.append(cur)
    out = f.copy()
    out["raw"], out["reason"], out["regime"] = list(raw), list(why), confirmed
    return out


def today_line(table: pd.DataFrame) -> str:
    last = table.iloc[-1]
    date = table.index[-1]
    d = date.strftime("%Y-%m-%d") if hasattr(date, "strftime") else str(date)
    state = "확정" if last.raw == last.regime else f"잠정(원시={KOR[last.raw]})"
    return f"{d} | {KOR[last.regime]}({last.regime}) | {last.reason} | {state}"
