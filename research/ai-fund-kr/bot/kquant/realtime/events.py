"""실시간 이벤트 타입. 모든 시각은 KST naive datetime."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime


@dataclass
class Trade:
    code: str
    ts: datetime
    price: float
    qty: int
    cum_vol: int = 0
    exec_strength: float | None = None   # 체결강도(매수체결량/매도체결량×100), 증권사 제공값
    side: int = 0                        # +1 매수체결, -1 매도체결, 0 모름
    kind: str = "trade"


@dataclass
class Book:
    code: str
    ts: datetime
    asks: list = field(default_factory=list)   # [(가격, 잔량)] 1호가부터
    bids: list = field(default_factory=list)
    total_ask: int = 0
    total_bid: int = 0
    kind: str = "book"


@dataclass
class Status:
    """종목/시장 상태 변화. code='MARKET'이면 시장 전체(서킷브레이커·사이드카)."""
    code: str
    ts: datetime
    flag: str          # "VI" | "HALT" | "CB" | "SIDECAR" | "WARN:<사유>" | "DISCLOSURE:<제목>"
    on: bool = True
    kind: str = "status"


def to_json(ev) -> str:
    d = asdict(ev)
    d["ts"] = ev.ts.isoformat()
    return json.dumps(d, ensure_ascii=False)


def from_json(line: str):
    d = json.loads(line)
    d["ts"] = datetime.fromisoformat(d["ts"])
    k = d.get("kind")
    if k == "trade":
        return Trade(**d)
    if k == "book":
        d["asks"] = [tuple(x) for x in d["asks"]]
        d["bids"] = [tuple(x) for x in d["bids"]]
        return Book(**d)
    if k == "status":
        return Status(**d)
    raise ValueError(f"알 수 없는 이벤트: {k}")
