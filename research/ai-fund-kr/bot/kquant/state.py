"""봇 상태(JSON)와 매매 일지(CSV). 재시작해도 이어서 동작하도록 디스크에 저장한다."""
from __future__ import annotations

import csv
import json
import os
from datetime import datetime
from pathlib import Path

DEFAULT = {
    "peak_equity": 0.0,
    "day_start": {"date": None, "equity": 0.0},
    "positions": {},        # ticker -> {strategy, entry_price, stop, entry_date, highest_close, bars_held}
    "halted": None,         # 정지 사유 문자열 (None이면 정상)
    "regime": {"confirmed": "ranging", "line": ""},
    "pending_entries": [],  # 아침에 계산한 진입 후보
    "pending_exits": [],    # 아침에 계산한 전략 청산 대상
    "open_orders": [],
    "jobs_done": {},        # date -> [job names]
    "blocklist": {},
    "intraday": {},         # 장중(분봉) 계층 포지션: ticker -> {qty, entry, stop, t}. 일봉 엔진은 건드리지 않음
}


class State:
    def __init__(self, state_dir: str):
        self.dir = Path(state_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / "state.json"
        self.data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        for k, v in DEFAULT.items():
            self.data.setdefault(k, json.loads(json.dumps(v)))

    def __getitem__(self, k):
        return self.data[k]

    def __setitem__(self, k, v):
        self.data[k] = v

    def save(self) -> None:
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        os.replace(tmp, self.path)  # 원자적 교체: 저장 중 전원이 나가도 파일이 깨지지 않음

    def journal(self, kind: str, **row) -> None:
        """모든 주문·체결·정지 이벤트를 CSV로 남긴다(AUDITOR 대사용)."""
        f = self.dir / "journal.csv"
        new = not f.exists()
        row = {"ts": datetime.now().isoformat(timespec="seconds"), "kind": kind, **row}
        with f.open("a", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            if new:
                w.writerow(["ts", "kind", "detail"])
            w.writerow([row.pop("ts"), row.pop("kind"), json.dumps(row, ensure_ascii=False, default=str)])

    def job_done(self, date: str, job: str) -> bool:
        return job in self.data["jobs_done"].get(date, [])

    def mark_job(self, date: str, job: str) -> None:
        self.data["jobs_done"] = {date: self.data["jobs_done"].get(date, []) + [job]}  # 오늘 것만 유지
