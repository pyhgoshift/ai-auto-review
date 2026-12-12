"""국면별 전략 레지스트리."""
from .base import Entry, Strategy
from .calm import CalmTrend
from .freefall import FreeFallNoEntry
from .nervous import NervousTrend
from .ranging import RangingReversion

CLASSES = {"calm": CalmTrend, "ranging": RangingReversion, "nervous": NervousTrend, "freefall": FreeFallNoEntry}


def build(params_by_regime: dict) -> dict[str, Strategy]:
    return {k: cls(params_by_regime.get(k, {})) for k, cls in CLASSES.items()}


__all__ = ["Entry", "Strategy", "build", "CLASSES"]
