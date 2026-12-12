"""급락(freefall): 신규 진입 없음. 보유분은 각자의 스톱으로만 관리한다."""
from __future__ import annotations

from .base import Strategy


class FreeFallNoEntry(Strategy):
    name = "freefall"
    allows_entry = False

    def entry(self, ind, i):
        return None
