"""장중 계층 CLI: 실시간(KIS) / 리플레이 / 데모, 그리고 장후 복기."""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from ..notifier import Notifier
from ..state import State
from .brier import PredictionLog, label, report
from .events import from_json, to_json
from .loop import IntradayRunner, synthetic_events

log = logging.getLogger("kquant")
KST = ZoneInfo("Asia/Seoul")


def _now() -> datetime:
    return datetime.now(KST).replace(tzinfo=None)


def _paper(cfg, runner_ref):
    from ..broker.paper import PaperBroker

    def price_fn(code):
        ts = runner_ref[0].eng.t.get(code)
        last = ts.bb.cur.close if (ts and ts.bb.cur) else (ts.bars[-1].close if ts and ts.bars else ts.prev_close)
        return last, (last / ts.prev_close - 1) * 100
    return PaperBroker(cfg["state_dir"], price_fn, cfg["costs"], cfg["universe"]["asset_type"], cfg["initial_cash"],
                       clock=lambda: runner_ref[0].eng.clock or _now())


def _judge(cfg):
    if not cfg["realtime"].get("use_llm"):
        return None
    from .llm_judge import HaikuJudge
    return HaikuJudge(cfg["realtime"])


def run_intraday(cfg: dict, demo: bool = False, replay: str | None = None) -> None:
    rt = cfg["realtime"]
    if demo:
        cfg = {**cfg, "state_dir": str(Path(cfg["state_dir"]) / "demo_intraday"),
               "realtime": {**rt, "require_calibration": False}}
        print("⚠ DEMO: 가상 체결 데이터, 보정 없이 진입 허용(paper 전용). 숫자는 성과가 아니라 동작 확인용입니다.")
        if cfg["mode"] != "paper":
            raise SystemExit("--demo 는 mode: paper 에서만 실행합니다.")
        import shutil
        shutil.rmtree(cfg["state_dir"], ignore_errors=True)   # 데모는 매번 새 계좌로
    st = State(cfg["state_dir"])
    ref: list = [None]
    if demo or replay:
        events = []
        if demo:
            day = _now().replace(hour=0, minute=0, second=0, microsecond=0)
            events = list(synthetic_events({c: 30_000.0 for c in rt["tickers"]}, day, drift=0.00001))
        else:
            events = [from_json(x) for x in Path(replay).read_text(encoding="utf-8").splitlines() if x.strip()]
        prev = {c: 30_000.0 for c in rt["tickers"]} if demo else _prev_close_from_events(events, rt["tickers"])
        broker = _paper(cfg, ref)
        runner = IntradayRunner(cfg, broker, st, Notifier(), prev, judge=_judge(cfg))
        ref[0] = runner
        runner.on_events(events)
        b = broker.get_balance()
        print(f"완료: 이벤트 {len(events):,}건, 자산 {b.equity:,.0f}원, 정지={st['halted']}, "
              f"장중보유={list(st['intraday'])}, 버린 체결={sum(t.bb.dropped for t in runner.eng.t.values())}")
        print(run_review(cfg, runner.eng.clock.date().isoformat(), False))
        return
    _run_live(cfg, st)


def _prev_close_from_events(events, codes) -> dict[str, float]:
    """리플레이용: 기록 파일 첫 줄에 prev_close 상태 이벤트가 없으면 첫 체결가로 근사(추정)."""
    out = {}
    for ev in events:
        if getattr(ev, "kind", "") == "trade" and ev.code in codes and ev.code not in out:
            out[ev.code] = ev.price
    return out


def _run_live(cfg: dict, st: State) -> None:
    from ..broker.kis import KISBroker
    from . import kis_ws
    rt = cfg["realtime"]
    if cfg["mode"] == "paper":
        raise SystemExit("실시간은 mode: kis_mock 이상에서 실행합니다(paper는 --demo/--replay).")
    broker = KISBroker(cfg["state_dir"])
    prev = {}
    for c in rt["tickers"]:
        q = broker.get_quote(c)
        prev[c] = q.price / (1 + q.change_pct / 100)   # 전일 종가 근사(등락률 반올림 오차 가능)
    runner = IntradayRunner(cfg, broker, st, Notifier(), prev, clock=_now, judge=_judge(cfg))
    rec = Path(cfg["state_dir"]) / "realtime" / f"ticks_{_now():%Y-%m-%d}.jsonl"
    rec.parent.mkdir(parents=True, exist_ok=True)

    def on_events(evs):
        with rec.open("a", encoding="utf-8") as fh:     # 리플레이·사후 검증용 원본 기록
            for e in evs:
                fh.write(to_json(e) + "\n")
        runner.on_events(evs)

    async def clock_task():
        while _now().strftime("%H:%M") < "15:25":
            runner.tick(_now())
            await asyncio.sleep(1)

    async def main():
        ws = asyncio.create_task(kis_ws.stream(rt["tickers"], on_events, today=lambda: _now().date()))
        ck = asyncio.create_task(clock_task())
        done, pending = await asyncio.wait({ws, ck}, return_when=asyncio.FIRST_COMPLETED)
        for p in pending:
            p.cancel()
        for d in done:
            if d is ws and d.exception():
                runner.brake([f"실시간 연결 종료: {type(d.exception()).__name__}"])

    if not os.environ.get("KIS_APP_KEY"):
        raise SystemExit("KIS_APP_KEY가 없습니다(.env).")
    asyncio.run(main())


def run_review(cfg: dict, day: str | None, fit: bool) -> str:
    rt = cfg["realtime"]
    plog = PredictionLog(cfg["state_dir"])
    day = day or _now().date().isoformat()
    closes: dict = {}
    for b in plog.read("bar", day):
        closes.setdefault(b["code"], {})[b["t"]] = b["close"]
    rows = label(plog.read("pred", day), closes, rt["horizon_min"], rt["label_cost_pct"])
    rep = report(day, rows, plog.read("fill", day), plog.read("esc", day))
    out = Path(cfg["state_dir"]) / f"review_{day}.md"
    out.write_text(rep, encoding="utf-8")
    if fit:
        from .scorer import PlattCalibrator
        allrows = []
        for d in plog.days():
            cl: dict = {}
            for b in plog.read("bar", d):
                cl.setdefault(b["code"], {})[b["t"]] = b["close"]
            allrows += label(plog.read("pred", d), cl, rt["horizon_min"], rt["label_cost_pct"])
        cal = PlattCalibrator(Path(cfg["state_dir"]) / "realtime_calibration.json", rt["calibration_min_samples"])
        ok = cal.fit([r["raw"] for r in allrows], [r["y"] for r in allrows])
        rep += (f"\n\n보정기 재학습: {'완료' if ok else '보류'} (표본 {len(allrows)}건, 최소 {rt['calibration_min_samples']}"
                f"{', a=%.3f b=%.3f' % (cal.a, cal.b) if ok else ''})")
    return rep + f"\n\n저장: {out}"
