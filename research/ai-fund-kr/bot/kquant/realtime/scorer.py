"""반사 계층(기본): 결정론적 코드 점수기 + 플랫(Platt) 확률 보정.

점수기는 스냅샷만 본다. confidence는 보정기가 학습되기 전에는 '확률이 아닌 점수'이며
calibrated=False로 표시되어 진입 게이트를 통과하지 못한다(섀도 모드).
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from .schema import Decision
from .state_engine import Snapshot

BLOCK_PREFIX = ("VI", "HALT", "WARN", "DISCLOSURE", "CB", "SIDECAR")


def _sig(z: float) -> float:
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))


class PlattCalibrator:
    """p = σ(a·raw + b). 라벨된 예측이 min_samples 이상일 때만 학습한다."""

    def __init__(self, path: str | Path | None = None, min_samples: int = 200):
        self.path = Path(path) if path else None
        self.min_samples = min_samples
        self.a, self.b, self.n = 1.0, 0.0, 0
        if self.path and self.path.exists():
            d = json.loads(self.path.read_text(encoding="utf-8"))
            self.a, self.b, self.n = d["a"], d["b"], d["n"]

    @property
    def fitted(self) -> bool:
        return self.n >= self.min_samples

    def fit(self, raws: list[float], ys: list[int], iters: int = 200) -> bool:
        if len(raws) < self.min_samples or len(set(ys)) < 2:
            return False
        a, b = 1.0, 0.0
        for _ in range(iters):   # 뉴턴법(2변수 로지스틱 회귀)
            ga = gb = haa = hab = hbb = 0.0
            for x, y in zip(raws, ys):
                p = _sig(a * x + b)
                w = p * (1 - p) + 1e-9
                ga += (p - y) * x
                gb += p - y
                haa += w * x * x
                hab += w * x
                hbb += w
            haa += 1e-6     # 약한 정규화로 특이행렬 방지
            hbb += 1e-6
            det = haa * hbb - hab * hab
            if abs(det) < 1e-12:
                break
            da = (hbb * ga - hab * gb) / det
            db = (haa * gb - hab * ga) / det
            a, b = a - da, b - db
            if abs(da) + abs(db) < 1e-8:
                break
        self.a, self.b, self.n = a, b, len(raws)
        if self.path:
            self.path.write_text(json.dumps({"a": a, "b": b, "n": self.n}), encoding="utf-8")
        return True

    def __call__(self, raw: float) -> float:
        return _sig(self.a * raw + self.b)


class CodeScorer:
    """장중 롱 전용 모멘텀 확인 점수기. 가중치는 시작점일 뿐이며 장후 복기·백테스트로만 바꾼다."""

    W = {"trend": 0.8, "vwap": 0.15, "r30": 0.10, "cs": 0.012, "imb": 0.6, "vr": 0.25}

    def __init__(self, rt: dict, risk: dict, calibrator: PlattCalibrator | None = None):
        self.rt, self.r, self.cal = rt, risk, calibrator

    def risk_state(self, s: Snapshot) -> str:
        dd_frac = s.dd / self.r["max_drawdown_pct"]
        day_frac = max(0.0, -s.dpnl) / self.r["daily_loss_pct"]
        worst = max(dd_frac, day_frac)
        if worst >= 0.8:
            return "reduce"
        if worst >= 0.5:
            return "near_limit"
        return "safe"

    def flow_alert(self, s: Snapshot) -> list[str]:
        why = [f for f in s.flags if f.startswith(BLOCK_PREFIX)]
        if s.imb5 is not None and s.imb5 <= self.rt["imbalance_alert"]:
            why.append(f"매도잔량 우위 {s.imb5:.2f}")
        if s.up is not None and s.up < self.rt["min_dist_to_limit_pct"]:
            why.append(f"상한가 근접 {s.up:.1f}%")
        if s.dn is not None and s.dn < self.rt["min_dist_to_limit_pct"]:
            why.append(f"하한가 근접 {s.dn:.1f}%")
        if s.age > self.rt["max_snapshot_age_sec"]:
            why.append(f"시세 정체 {s.age:.0f}s")
        return why

    def score(self, s: Snapshot, regime: str) -> Decision:
        q, notes = 0, []
        trend = s.ma == 1 and (s.vwap_d or 0) > 0
        if trend:
            q += 1
            notes.append("추세(5MA>20MA, VWAP 위)")
        if (s.cs or 0) >= self.rt["min_exec_strength"] and (s.imb5 or 0) >= 0.1:
            q += 1
            notes.append("수급(체결강도·잔량)")
        if s.spr_tk is not None and s.spr_tk <= self.rt["max_spread_ticks"] and (s.vr or 0) >= 1.2:
            q += 1
            notes.append("유동성(스프레드·거래량)")
        direction = "long" if (trend and (s.r30 or 0) > 0 and s.n >= 30) else "neutral"
        w = self.W
        raw = (w["trend"] * (1 if trend else -1) + w["vwap"] * max(-3, min(3, s.vwap_d or 0))
               + w["r30"] * max(-5, min(5, s.r30 or 0)) + w["cs"] * ((s.cs or 100) - 100)
               + w["imb"] * (s.imb5 or 0) + w["vr"] * (min(3, s.vr or 1) - 1))
        alerts = self.flow_alert(s)
        cal = bool(self.cal and self.cal.fitted)
        conf = self.cal(raw) if cal else _sig(raw)
        return Decision(code=s.code, t=s.t, regime=regime, direction=direction, flow_alert=bool(alerts),
                        setup_quality=q, confidence=round(conf, 4), risk_state=self.risk_state(s),
                        rationale="; ".join(notes + alerts)[:200], calibrated=cal, raw=round(raw, 4))
