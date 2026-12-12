"""DART 공시 기반 매매 금지 목록 (OpenDART list.json).

최근 N일 '주요사항보고서' 등에서 키워드(전환사채·유상증자 등)가 들어간 공시를 낸 종목을 막는다.
시장조치(관리·경고·거래정지·VI)는 시세 조회 시 broker Quote.flags로 실시간 점검한다.
"""
from __future__ import annotations

import os
from datetime import date, timedelta

import requests

URL = "https://opendart.fss.or.kr/api/list.json"


def fetch_blocklist(keywords: list[str], lookback_days: int = 90, api_key: str | None = None,
                    session: requests.Session | None = None, max_pages: int = 30) -> dict:
    key = api_key or os.environ.get("DART_API_KEY", "")
    if not key:
        raise RuntimeError("DART_API_KEY 환경변수가 필요합니다.")
    s = session or requests.Session()
    end = date.today()
    out: dict = {}
    for ty in ("B", "I"):   # B: 주요사항보고, I: 거래소공시
        # list.json은 corp_code 없이 조회하면 기간이 3개월로 제한된다
        bgn = end - timedelta(days=min(lookback_days, 90))
        for page in range(1, max_pages + 1):
            r = s.get(URL, timeout=15, params={"crtfc_key": key, "bgn_de": bgn.strftime("%Y%m%d"),
                                              "end_de": end.strftime("%Y%m%d"), "pblntf_ty": ty,
                                              "page_no": page, "page_count": 100})
            r.raise_for_status()
            d = r.json()
            if d.get("status") == "013":   # 조회 결과 없음
                break
            if d.get("status") != "000":
                raise RuntimeError(f"OpenDART 오류 {d.get('status')}: {d.get('message')}")
            for it in d.get("list", []):
                code, name = it.get("stock_code", "").strip(), it.get("report_nm", "")
                hit = next((k for k in keywords if k in name), None)
                if code and hit and code not in out:
                    out[code] = f"{it.get('rcept_dt')} {hit} 공시 (접수번호 {it.get('rcept_no')})"
            if page >= int(d.get("total_page", 1)):
                break
    return out
