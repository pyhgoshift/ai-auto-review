"""결정 스키마(JSON Schema) + 진입 게이트 + 사이징 + 상위 검토(에스컬레이션) 판정.

게이트·사이징·에스컬레이션은 모두 코드다. 판단 계층(코드 점수기 또는 LLM)은 Decision만 낸다.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass

REGIMES = ("calm", "ranging", "nervous", "freefall")
DIRECTIONS = ("long", "neutral")
RISK_STATES = ("safe", "near_limit", "reduce")

DECISION_SCHEMA = {
    "type": "object",
    "properties": {
        "regime": {"type": "string", "enum": list(REGIMES)},
        "direction": {"type": "string", "enum": list(DIRECTIONS)},
        "flow_alert": {"type": "boolean"},
        "setup_quality": {"type": "integer", "enum": [0, 1, 2, 3]},
        "confidence": {"type": "number"},
        "risk_state": {"type": "string", "enum": list(RISK_STATES)},
        "rationale": {"type": "string"},
    },
    "required": ["regime", "direction", "flow_alert", "setup_quality", "confidence", "risk_state", "rationale"],
    "additionalProperties": False,
}


@dataclass
class Decision:
    code: str
    t: str
    regime: str
    direction: str
    flow_alert: bool
    setup_quality: int
    confidence: float          # P(지평 h분 뒤 비용 차감 수익 > 0). calibrated=False면 확률이 아님
    risk_state: str
    rationale: str = ""
    calibrated: bool = False
    raw: float = 0.0           # 보정 전 점수(로짓)
    source: str = "code"       # code | code+llm

    def to_dict(self) -> dict:
        return asdict(self)


def validate(d: dict) -> list[str]:
    """DECISION_SCHEMA 검증(외부 라이브러리 없이). 오류 목록을 반환, 비어 있으면 통과."""
    errs = []
    props = DECISION_SCHEMA["properties"]
    for k in DECISION_SCHEMA["required"]:
        if k not in d:
            errs.append(f"필드 없음: {k}")
    for k in d:
        if k not in props:
            errs.append(f"허용되지 않은 필드: {k}")
    for k, spec in props.items():
        if k not in d:
            continue
        v = d[k]
        t = spec["type"]
        ok = {"string": isinstance(v, str), "boolean": isinstance(v, bool),
              "integer": isinstance(v, int) and not isinstance(v, bool),
              "number": isinstance(v, (int, float)) and not isinstance(v, bool)}[t]
        if not ok:
            errs.append(f"{k} 타입 오류")
        elif "enum" in spec and v not in spec["enum"]:
            errs.append(f"{k} 허용값 아님: {v!r}")
    c = d.get("confidence")
    if isinstance(c, (int, float)) and not (0.0 <= c <= 1.0 and math.isfinite(c)):
        errs.append("confidence 범위(0~1) 밖")
    return errs


def entry_gate(dec: Decision, rt: dict) -> list[str]:
    """진입 조건. 빈 목록이면 통과(모든 조건 충족)."""
    why = []
    if dec.direction != "long":
        why.append("direction≠long")
    if dec.setup_quality < rt["min_setup_quality"]:
        why.append(f"setup_quality {dec.setup_quality}<{rt['min_setup_quality']}")
    if not dec.confidence > rt["enter_confidence"]:
        why.append(f"confidence {dec.confidence:.2f}≤{rt['enter_confidence']}")
    if dec.flow_alert:
        why.append("flow_alert")
    if dec.risk_state != "safe":
        why.append(f"risk_state={dec.risk_state}")
    if dec.regime == "freefall":
        why.append("regime=freefall")
    if rt.get("require_calibration", True) and not dec.calibrated:
        why.append("확률 미보정(섀도 모드: 기록만)")
    return why


def kelly_risk_fraction(p: float, payoff: float) -> float:
    """켈리 비율 f* = p − (1−p)/b. 여기서 b = 평균이익/평균손실(스톱까지 손실 1 기준).
    f*는 '한 번에 위험에 노출할 자본 비율'로 해석한다(손실 = 스톱 거리)."""
    if payoff <= 0:
        return 0.0
    return max(0.0, p - (1 - p) / payoff)


def size_qty(equity: float, cash: float, entry: float, stop: float, p: float, payoff: float, r: dict,
             rt: dict, calibrated: bool) -> tuple[int, str]:
    """수량 = min(¼켈리 위험액, 거래당 리스크 1%, 종목 비중 20%, 현금)."""
    per_share = entry - stop
    if per_share <= 0 or entry <= 0 or equity <= 0:
        return 0, "스톱/가격 오류"
    caps = {
        "risk": equity * r["max_trade_risk_pct"] / 100 / per_share,
        "weight": equity * r["max_position_pct"] / 100 / entry,
        "cash": cash / (entry * 1.001),
    }
    if calibrated:
        caps["kelly"] = equity * kelly_risk_fraction(p, payoff) * rt["kelly_mult"] / per_share
    else:   # 보정 전에는 켈리 계산 불가 → 보수적 고정 리스크
        caps["fixed"] = equity * r["risk_per_trade_pct"] / 100 / per_share
    k = min(caps, key=caps.get)
    return max(0, int(math.floor(caps[k]))), k


def escalation(dec: Decision, market_flags: list | set, holding: bool, rt: dict) -> str | None:
    """상위(사람/Opus) 검토가 필요한 상황인지. 반환값이 있으면 신규 진입을 멈춘다.

    해석(README 참고): confidence<0.60 기준은 '보유 중이거나 long 판단인 종목'에만 적용한다.
    관망(neutral) 종목의 낮은 확신은 정상이므로 매 봉 검토를 올리지 않는다.
    """
    if dec.regime == "freefall":
        return "국면 freefall"
    if {"CB", "SIDECAR"} & set(market_flags):
        return "서킷브레이커/사이드카 발동"
    if (holding or dec.direction == "long") and dec.calibrated and dec.confidence < rt["escalate_below"]:
        return f"확신 낮음 {dec.confidence:.2f}<{rt['escalate_below']}"
    return None
