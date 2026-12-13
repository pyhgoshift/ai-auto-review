"""한국투자증권 KIS 실시간(WebSocket) 클라이언트와 메시지 파서.

⚠ 필드 위치·URL·TR 코드는 공개 샘플을 바탕으로 한 것이며, 사용 전 KIS Developers 공식 문서
   (실시간 국내주식 체결가 H0STCNT0, 호가 H0STASP0)와 반드시 대조하라. 틀리면 parse_*가
   ValueError를 내고 해당 메시지를 버린다(잘못된 숫자로 주문하지 않기 위해).
- 승인키: POST {REST_BASE}/oauth2/Approval  body {grant_type, appkey, secretkey}
- 접속: 모의 ws://ops.koreainvestment.com:31000 / 실전 :21000 (+ /tryitout/H0STCNT0 경로)
- 데이터 메시지: "0|TR_ID|건수|f0^f1^..."  (암호화 메시지는 "1|..." → 이 봇은 구독하지 않음)
- 제어 메시지: JSON. header.tr_id == "PINGPONG" 이면 같은 내용을 되돌려 보낸다.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import date, datetime

from .events import Book, Trade

log = logging.getLogger("kquant")

WS_MOCK = "ws://ops.koreainvestment.com:31000"
WS_REAL = "ws://ops.koreainvestment.com:21000"
TR_TRADE, TR_BOOK = "H0STCNT0", "H0STASP0"

# H0STCNT0 필드 위치 (검증 필요)
T_CODE, T_TIME, T_PRICE, T_HIGH, T_LOW, T_QTY, T_CUM, T_STRENGTH, T_SIDE = 0, 1, 2, 8, 9, 12, 13, 18, 21
T_NFIELDS = 46
# H0STASP0 필드 위치 (검증 필요)
B_CODE, B_TIME, B_ASK0, B_BID0, B_ASKQ0, B_BIDQ0, B_TOTA, B_TOTB = 0, 1, 3, 13, 23, 33, 43, 44
B_NFIELDS = 59


def _ts(d: date, hhmmss: str) -> datetime:
    if len(hhmmss) != 6 or not hhmmss.isdigit():
        raise ValueError(f"시각 형식 오류: {hhmmss!r}")
    return datetime(d.year, d.month, d.day, int(hhmmss[:2]), int(hhmmss[2:4]), int(hhmmss[4:]))


def _chunks(payload: str, n_fields: int, count: int) -> list[list[str]]:
    f = payload.split("^")
    if len(f) < n_fields * count:
        raise ValueError(f"필드 수 부족: {len(f)} < {n_fields}×{count}")
    return [f[i * n_fields:(i + 1) * n_fields] for i in range(count)]


def parse_trade(payload: str, count: int, d: date) -> list[Trade]:
    out = []
    for f in _chunks(payload, T_NFIELDS, count):
        price, qty = float(f[T_PRICE]), int(f[T_QTY])
        if price <= 0 or qty < 0:
            raise ValueError("가격/수량 이상")
        side = {"1": 1, "5": -1}.get(f[T_SIDE], 0)
        out.append(Trade(f[T_CODE], _ts(d, f[T_TIME]), price, qty, int(f[T_CUM]), float(f[T_STRENGTH]), side))
    return out


def parse_book(payload: str, count: int, d: date) -> list[Book]:
    out = []
    for f in _chunks(payload, B_NFIELDS, count):
        asks = [(float(f[B_ASK0 + i]), int(f[B_ASKQ0 + i])) for i in range(10)]
        bids = [(float(f[B_BID0 + i]), int(f[B_BIDQ0 + i])) for i in range(10)]
        out.append(Book(f[B_CODE], _ts(d, f[B_TIME]), [a for a in asks if a[0] > 0], [b for b in bids if b[0] > 0],
                        int(f[B_TOTA]), int(f[B_TOTB])))
    return out


def parse_message(raw: str, d: date):
    """반환: ("data", [이벤트...]) | ("pingpong", raw) | ("control", dict) | ("skip", 이유)"""
    if raw[:1] in ("0", "1"):
        parts = raw.split("|", 3)
        if len(parts) != 4:
            return "skip", "형식 오류"
        enc, tr, cnt, payload = parts
        if enc == "1":
            return "skip", "암호화 메시지(미구독)"
        try:
            n = int(cnt)
            if tr == TR_TRADE:
                return "data", parse_trade(payload, n, d)
            if tr == TR_BOOK:
                return "data", parse_book(payload, n, d)
        except ValueError as e:
            return "skip", f"{tr} 파싱 실패: {e}"
        return "skip", f"미지원 TR {tr}"
    try:
        msg = json.loads(raw)
    except json.JSONDecodeError:
        return "skip", "JSON 아님"
    if msg.get("header", {}).get("tr_id") == "PINGPONG":
        return "pingpong", raw
    return "control", msg


def subscribe_msg(approval_key: str, tr_id: str, code: str, on: bool = True) -> str:
    return json.dumps({"header": {"approval_key": approval_key, "custtype": "P", "tr_type": "1" if on else "2",
                                  "content-type": "utf-8"},
                       "body": {"input": {"tr_id": tr_id, "tr_key": code}}})


def get_approval_key(session=None) -> str:
    """승인키 발급. 키 값은 로그·알림에 절대 남기지 않는다."""
    import requests
    s = session or requests.Session()
    base = os.environ.get("KIS_BASE_URL", "https://openapivts.koreainvestment.com:29443")
    r = s.post(f"{base}/oauth2/Approval", json={"grant_type": "client_credentials",
                                                 "appkey": os.environ["KIS_APP_KEY"],
                                                 "secretkey": os.environ["KIS_APP_SECRET"]}, timeout=10)
    r.raise_for_status()
    return r.json()["approval_key"]


async def stream(codes: list[str], on_events, ws_url: str | None = None, approval_key: str | None = None,
                 today=date.today):
    """체결+호가를 구독해 on_events(list)를 호출. 연결이 끊기면 예외를 올려 상위에서 재시작/정지 판단.

    `websockets` 패키지가 필요하다(선택 의존성). 종목당 2건(체결·호가)을 구독하므로 KIS의 세션당
    구독 한도를 넘지 않게 종목 수를 제한하라.
    """
    import websockets  # 선택 의존성
    base = os.environ.get("KIS_BASE_URL", "")
    url = ws_url or (WS_MOCK if ("vts" in base or not base) else WS_REAL)
    key = approval_key or get_approval_key()
    async with websockets.connect(url, ping_interval=None) as ws:
        for c in codes:
            for tr in (TR_TRADE, TR_BOOK):
                await ws.send(subscribe_msg(key, tr, c))
        async for raw in ws:
            kind, val = parse_message(raw, today())
            if kind == "data":
                on_events(val)
            elif kind == "pingpong":
                await ws.send(val)
            elif kind == "control":
                body = val.get("body", {})
                if body.get("rt_cd") not in (None, "0"):
                    log.warning("구독 응답 오류: %s", body.get("msg1"))
            else:
                log.debug("skip: %s", val)
