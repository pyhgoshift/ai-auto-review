"""한국투자증권 KIS Developers REST 연결 (기본: 모의투자 서버).

⚠ API 사양(TR ID, 필드명, 호출 한도)은 바뀔 수 있다. 실행 전에 KIS Developers 공식 문서와
  github.com/koreainvestment/open-trading-api 샘플로 아래 TR 표를 반드시 대조할 것.
⚠ 실전 서버 주소는 코드에 넣지 않는다. 환경변수 KIS_BASE_URL로만 바꾸며, live 모드는 config.assert_live_approved()가 막는다.
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

import requests

from .base import Balance, Broker, Holding, OrderResult, Quote

MOCK_URL = "https://openapivts.koreainvestment.com:29443"

# (실전 TR, 모의 TR) - 2024년 이후 주문 TR 변경분 반영. 공식 문서로 재확인 필요.
TR = {
    "price":   ("FHKST01010100", "FHKST01010100"),   # 주식현재가 시세
    "buy":     ("TTTC0012U", "VTTC0012U"),           # 현금 매수
    "sell":    ("TTTC0011U", "VTTC0011U"),           # 현금 매도
    "cancel":  ("TTTC0013U", "VTTC0013U"),           # 정정/취소
    "balance": ("TTTC8434R", "VTTC8434R"),           # 잔고 조회
}

# 종목상태구분코드(iscd_stat_cls_code) → 진입 금지 사유
STATUS_BLOCK = {"51": "관리종목", "52": "투자위험", "53": "투자경고", "58": "거래정지", "59": "단기과열"}
WARN_BLOCK = {"02": "투자경고", "03": "투자위험"}   # 시장경고코드(mrkt_warn_cls_code)


class KISError(RuntimeError):
    pass


class KISBroker(Broker):
    name = "kis"

    def __init__(self, state_dir: str, session: requests.Session | None = None, min_interval: float = 0.6):
        self.base = os.environ.get("KIS_BASE_URL") or MOCK_URL
        self.mock = "vts" in self.base
        self.key = os.environ.get("KIS_APP_KEY", "")
        self.secret = os.environ.get("KIS_APP_SECRET", "")
        self.cano = os.environ.get("KIS_ACCOUNT_NO", "")
        self.prdt = os.environ.get("KIS_ACCOUNT_PRODUCT", "01")
        if not (self.key and self.secret and self.cano):
            raise KISError("KIS_APP_KEY / KIS_APP_SECRET / KIS_ACCOUNT_NO 환경변수가 필요합니다(.env).")
        self.s = session or requests.Session()
        self.token_file = Path(state_dir) / ".kis_token.json"   # 토큰은 24시간 유효, 발급은 분당 1회 제한
        self.min_interval, self._last = min_interval, 0.0       # 모의투자는 초당 호출 한도가 낮다

    # ── 공통 ─────────────────────────────────────────
    def _tr(self, k: str) -> str:
        return TR[k][1 if self.mock else 0]

    def _token(self) -> str:
        if self.token_file.exists():
            t = json.loads(self.token_file.read_text())
            if datetime.fromisoformat(t["expires"]) > datetime.now() + timedelta(minutes=10):
                return t["access_token"]
        r = self.s.post(f"{self.base}/oauth2/tokenP", timeout=10,
                        json={"grant_type": "client_credentials", "appkey": self.key, "appsecret": self.secret})
        r.raise_for_status()
        d = r.json()
        if "access_token" not in d:
            raise KISError(f"토큰 발급 실패: {d.get('error_description', d)}")
        exp = datetime.now() + timedelta(seconds=int(d.get("expires_in", 86400)))
        self.token_file.write_text(json.dumps({"access_token": d["access_token"], "expires": exp.isoformat()}))
        os.chmod(self.token_file, 0o600)
        return d["access_token"]

    def _headers(self, tr_id: str) -> dict:
        return {
            "content-type": "application/json; charset=utf-8",
            "authorization": f"Bearer {self._token()}",
            "appkey": self.key, "appsecret": self.secret,
            "tr_id": tr_id, "custtype": "P",
        }

    def _call(self, method: str, path: str, tr: str, **kw) -> dict:
        wait = self.min_interval - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        r = self.s.request(method, f"{self.base}{path}", headers=self._headers(self._tr(tr)), timeout=10, **kw)
        self._last = time.monotonic()
        r.raise_for_status()
        d = r.json()
        if d.get("rt_cd") not in ("0", None):
            raise KISError(f"[{tr}] {d.get('msg_cd')} {d.get('msg1')}")
        return d

    # ── 시세 ─────────────────────────────────────────
    def get_quote(self, ticker):
        d = self._call("GET", "/uapi/domestic-stock/v1/quotations/inquire-price", "price",
                       params={"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": ticker})
        o = d["output"]
        flags = []
        if o.get("iscd_stat_cls_code") in STATUS_BLOCK:
            flags.append(STATUS_BLOCK[o["iscd_stat_cls_code"]])
        if o.get("mrkt_warn_cls_code") in WARN_BLOCK:
            flags.append(WARN_BLOCK[o["mrkt_warn_cls_code"]])
        if o.get("temp_stop_yn") == "Y":
            flags.append("임시정지")
        if o.get("vi_cls_code") not in (None, "", "N"):
            flags.append("VI 발동")
        return Quote(ticker, float(o["stck_prpr"]), float(o.get("prdy_ctrt", 0) or 0), datetime.now(), flags)

    # ── 잔고 ─────────────────────────────────────────
    def get_balance(self):
        d = self._call("GET", "/uapi/domestic-stock/v1/trading/inquire-balance", "balance", params={
            "CANO": self.cano, "ACNT_PRDT_CD": self.prdt, "AFHR_FLPR_YN": "N", "OFL_YN": "",
            "INQR_DVSN": "02", "UNPR_DVSN": "01", "FUND_STTL_ICLD_YN": "N", "FNCG_AMT_AUTO_RDPT_YN": "N",
            "PRCS_DVSN": "00", "CTX_AREA_FK100": "", "CTX_AREA_NK100": ""})
        hs = {}
        for h in d.get("output1", []):
            q = int(float(h.get("hldg_qty", 0) or 0))
            if q > 0:
                hs[h["pdno"]] = Holding(q, float(h["pchs_avg_pric"]), float(h["prpr"]))
        s = (d.get("output2") or [{}])[0]
        cash = float(s.get("dnca_tot_amt", 0) or 0)          # 예수금(D+2 정산 전 금액 포함 여부는 문서 확인)
        equity = float(s.get("tot_evlu_amt", 0) or 0) or cash + sum(h.value for h in hs.values())
        return Balance(cash, equity, hs)

    # ── 주문 ─────────────────────────────────────────
    def place_limit(self, ticker, side, qty, price):
        body = {"CANO": self.cano, "ACNT_PRDT_CD": self.prdt, "PDNO": ticker,
                "ORD_DVSN": "00",                      # 00 = 지정가 (시장가 사용 안 함)
                "ORD_QTY": str(int(qty)), "ORD_UNPR": str(int(price))}
        try:
            d = self._call("POST", "/uapi/domestic-stock/v1/trading/order-cash", side, json=body)
        except (KISError, requests.RequestException) as e:
            return OrderResult(False, message=str(e))
        o = d.get("output", {})
        return OrderResult(True, order_id=o.get("ODNO", ""), org_no=o.get("KRX_FWDG_ORD_ORGNO", ""),
                           message=d.get("msg1", "접수"))

    def cancel(self, order):
        body = {"CANO": self.cano, "ACNT_PRDT_CD": self.prdt, "KRX_FWDG_ORD_ORGNO": order.get("org_no", ""),
                "ORGN_ODNO": order["order_id"], "ORD_DVSN": "00", "RVSE_CNCL_DVSN_CD": "02",  # 02 = 취소
                "ORD_QTY": "0", "ORD_UNPR": "0", "QTY_ALL_ORD_YN": "Y"}
        self._call("POST", "/uapi/domestic-stock/v1/trading/order-rvsecncl", "cancel", json=body)
        return True
