"""KRX 거래일 판정. exchange_calendars(XKRX)가 있으면 사용하고, 없으면 평일 + 수동 휴장일 목록."""
from __future__ import annotations

from datetime import date

_cal = None


def is_trading_day(d: date, extra_holidays: list[str] | None = None) -> bool:
    global _cal
    if d.isoformat() in set(extra_holidays or []):
        return False
    try:
        if _cal is None:
            import exchange_calendars as xc
            _cal = xc.get_calendar("XKRX")
        return bool(_cal.is_session(d.isoformat()))
    except Exception:  # noqa: BLE001 - 라이브러리 없거나 범위 밖이면 평일 기준
        return d.weekday() < 5
