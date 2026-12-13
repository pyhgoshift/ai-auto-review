"""장후 복기: 예측 기록 → 라벨(지평 h분 뒤 비용 차감 수익>0) → 브라이어 점수·신뢰도 구간 → 보고서.

개선안 '작성'은 사람(또는 Claude Code의 SKEPTIC/AUDITOR)이 한다. 이 모듈은 숫자만 만든다.
보정기 재학습도 사람이 `kquant review --fit` 으로 명시할 때만 한다(주 1회 원칙).
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path


class PredictionLog:
    def __init__(self, state_dir: str):
        self.dir = Path(state_dir) / "realtime"
        self.dir.mkdir(parents=True, exist_ok=True)

    def _f(self, kind: str, day: str) -> Path:
        return self.dir / f"{kind}_{day}.jsonl"

    def write(self, kind: str, day: str, row: dict) -> None:
        with self._f(kind, day).open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")

    def read(self, kind: str, day: str) -> list[dict]:
        f = self._f(kind, day)
        return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()] if f.exists() else []

    def days(self) -> list[str]:
        return sorted({p.stem.split("_", 1)[1] for p in self.dir.glob("pred_*.jsonl")})


def label(preds: list[dict], closes: dict[str, dict[str, float]], horizon_min: int, cost_pct: float) -> list[dict]:
    """closes: code -> {"HH:MM"(봉 종료): 종가}. 지평 끝 봉이 없으면(장 마감 등) 라벨하지 않는다."""
    out = []
    for p in preds:
        t_end = (datetime.strptime(p["t"], "%H:%M") + timedelta(minutes=horizon_min)).strftime("%H:%M")
        c = closes.get(p["code"], {}).get(t_end)
        if c is None:
            continue
        ret = (c / p["px"] - 1) * 100
        out.append({**p, "fwd_ret": round(ret, 4), "y": int(ret > cost_pct)})
    return out


def brier(rows: list[dict]) -> float | None:
    return sum((r["p"] - r["y"]) ** 2 for r in rows) / len(rows) if rows else None


def reliability(rows: list[dict], bins: int = 10) -> list[tuple[str, int, float, float]]:
    out = []
    for i in range(bins):
        lo, hi = i / bins, (i + 1) / bins
        g = [r for r in rows if lo <= r["p"] < hi or (i == bins - 1 and r["p"] == 1.0)]
        if g:
            out.append((f"{lo:.1f}-{hi:.1f}", len(g), sum(r["p"] for r in g) / len(g), sum(r["y"] for r in g) / len(g)))
    return out


def report(day: str, rows: list[dict], fills: list[dict], escalations: list[dict]) -> str:
    if not rows:
        return f"# 장후 복기 {day}\n\n라벨된 예측이 없습니다(데이터 부족)."
    base = sum(r["y"] for r in rows) / len(rows)
    b = brier(rows)
    clim = sum((base - r["y"]) ** 2 for r in rows) / len(rows)
    longs = [r for r in rows if r["direction"] == "long"]
    lines = [f"# 장후 복기 {day}", "",
             f"- 라벨된 예측 {len(rows)}건, 양(+) 비율 {base:.1%}",
             f"- 브라이어 점수 {b:.4f} (기준선: 항상 {base:.2f}로 예측 시 {clim:.4f}) → "
             + ("기준선보다 나음" if b < clim else "**기준선보다 나쁨: 점수기 개선 필요**"),
             f"- 보정 여부: {'보정됨' if any(r.get('calibrated') for r in rows) else '미보정(섀도 모드)'}",
             f"- long 판단 {len(longs)}건, 그중 적중 {sum(r['y'] for r in longs)}건",
             f"- 체결 {len(fills)}건, 상위 검토 요청 {len(escalations)}건", "",
             "## 신뢰도 구간 (예측 평균 vs 실제 비율)", "", "| 구간 | 건수 | 예측 | 실제 |", "|---|---|---|---|"]
    lines += [f"| {k} | {n} | {p:.2f} | {y:.2f} |" for k, n, p, y in reliability(rows)]
    missed = sorted([r for r in rows if r["direction"] != "long" and r["y"]], key=lambda r: -r["fwd_ret"])[:5]
    if missed:
        lines += ["", "## 놓친 기회 상위 5 (관망했지만 올랐던 봉)", ""]
        lines += [f"- {r['code']} {r['t']} +{r['fwd_ret']:.2f}% (p={r['p']:.2f}, q={r['q']})" for r in missed]
    lines += ["", "## 개선안 (최대 3개, 사람이 apply/skip 결정 → 백테스트·모의 재검증 → 주 1회 반영)", "",
              "1. (작성)", "2. (작성)", "3. (작성)"]
    return "\n".join(lines)
