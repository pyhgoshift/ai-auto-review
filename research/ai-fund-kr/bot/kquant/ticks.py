"""KRX 호가단위 (2023-01 개편 기준). 실행 전 거래소 규정을 확인할 것."""
from __future__ import annotations

import math

_STOCK = [(2_000, 1), (5_000, 5), (20_000, 10), (50_000, 50), (200_000, 100), (500_000, 500)]


def tick_size(price: float, asset_type: str = "stock") -> int:
    if asset_type == "etf":
        return 1 if price < 2_000 else 5
    for limit, t in _STOCK:
        if price < limit:
            return t
    return 1_000


def round_down(price: float, asset_type: str = "stock") -> int:
    t = tick_size(price, asset_type)
    return int(math.floor(price / t) * t)


def round_up(price: float, asset_type: str = "stock") -> int:
    t = tick_size(price, asset_type)
    return int(math.ceil(price / t) * t)


def add_ticks(price: float, n: int, asset_type: str = "stock") -> int:
    """price에서 n틱 위(+)/아래(-) 가격. 틱 경계를 넘을 때도 한 틱씩 이동한다."""
    p = round_up(price, asset_type) if n >= 0 else round_down(price, asset_type)
    step = 1 if n >= 0 else -1
    for _ in range(abs(n)):
        t = tick_size(p if step > 0 else p - 1, asset_type)
        p += step * t
    return int(p)
