"""실행 진입점.

python -m kquant run                 # 스케줄러 상주 실행 (서버의 systemd가 띄움)
python -m kquant job premarket       # 작업 1회 실행: premarket | entries | monitor | eod
python -m kquant status              # 상태·국면·보유·정지 사유 출력
python -m kquant resume --confirm    # 비상정지 후 사람이 수동 재개
python -m kquant backtest [--demo]   # 워크포워드 검증 (--demo: 가상 데이터로 동작 확인만)
python -m kquant intraday [--demo | --replay FILE]   # 장중 분봉 계층 (기본: KIS 실시간, 이벤트 기록)
python -m kquant review [--day YYYY-MM-DD] [--fit]  # 16:30 장후 복기(브라이어), --fit: 보정기 재학습(사람이 주 1회)
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from .calendar_kr import is_trading_day
from .config import load_config
from .data import load_daily, synthetic
from .notifier import Notifier
from .state import State

KST = ZoneInfo("Asia/Seoul")
log = logging.getLogger("kquant")


def kst_now() -> datetime:
    return datetime.now(KST).replace(tzinfo=None)   # 내부는 KST naive 시각으로 통일


def build_engine(cfg: dict):
    from .disclosure import fetch_blocklist
    from .engine import Engine

    st = State(cfg["state_dir"])
    cache = str(Path(cfg["state_dir"]) / "cache")
    start = (date.today() - timedelta(days=600)).isoformat()
    history = lambda t: load_daily(t, start, cache_dir=cache, max_cache_age_h=1)  # noqa: E731
    if cfg["mode"] == "paper":
        from .broker.paper import PaperBroker

        def price_fn(t):
            df = history(t)
            return float(df["Close"].iloc[-1]), float(df["Close"].pct_change().iloc[-1] * 100)
        broker = PaperBroker(cfg["state_dir"], price_fn, cfg["costs"], cfg["universe"]["asset_type"],
                             cfg["initial_cash"], clock=kst_now)
    else:
        from .broker.kis import KISBroker
        broker = KISBroker(cfg["state_dir"])
    import os
    d = cfg["disclosure"]
    bl = (lambda: fetch_blocklist(d["keywords"], d["lookback_days"])) if os.environ.get("DART_API_KEY") else None
    return Engine(cfg, broker, st, Notifier(), history, clock=kst_now, blocklist_fn=bl)


def run_loop(cfg: dict) -> None:
    eng = build_engine(cfg)
    sch = cfg["schedule"]
    w0, w1 = cfg["risk"]["order_window"]
    eng.n.send(f"봇 시작 (mode={cfg['mode']})")
    last_monitor = None
    while True:
        now = kst_now()
        today, hm = now.date().isoformat(), now.strftime("%H:%M")
        try:
            if is_trading_day(now.date(), sch.get("extra_holidays")):
                plan = [("premarket", sch["premarket"]), ("entries", sch["entries"]),
                        ("entries2", sch["nervous_entry_after"]), ("eod", sch["eod"])]
                for job, at in plan:
                    if hm >= at and not eng.st.job_done(today, job) and (job != "eod" or eng.st.job_done(today, "premarket")):
                        if job.startswith("entries") and hm > w1:
                            eng.st.mark_job(today, job)   # 주문 시간이 지났으면 건너뜀
                            continue
                        getattr(eng, job.rstrip("2"))()
                        eng.st.mark_job(today, job)
                        eng.st.save()
                in_session = w0 <= hm <= w1
                if in_session and (last_monitor is None or (now - last_monitor).total_seconds() >= sch["monitor_every_min"] * 60):
                    eng.monitor()
                    last_monitor = now
        except Exception as e:  # noqa: BLE001 - 어떤 오류든 알리고 계속(주문은 risk_check가 막음)
            log.exception("작업 오류")
            eng.n.send(f"⚠ 작업 오류: {type(e).__name__}: {e}", "ERROR")
            time.sleep(60)
        time.sleep(20)


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ap = argparse.ArgumentParser(prog="kquant")
    ap.add_argument("--config", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("run")
    j = sub.add_parser("job")
    j.add_argument("name", choices=["premarket", "entries", "monitor", "eod"])
    sub.add_parser("status")
    rs = sub.add_parser("resume")
    rs.add_argument("--confirm", action="store_true")
    bt = sub.add_parser("backtest")
    bt.add_argument("--demo", action="store_true", help="가상 데이터로 파이프라인만 점검(성과 판단 금지)")
    it = sub.add_parser("intraday")
    it.add_argument("--demo", action="store_true", help="가상 체결로 파이프라인 점검(성과 판단 금지)")
    it.add_argument("--replay", default=None, help="기록된 이벤트 JSONL 재생")
    rv = sub.add_parser("review")
    rv.add_argument("--day", default=None)
    rv.add_argument("--fit", action="store_true", help="누적 라벨로 확률 보정기 재학습(사람이 명시할 때만)")
    a = ap.parse_args(argv)
    cfg = load_config(a.config)

    if a.cmd == "run":
        run_loop(cfg)
    elif a.cmd == "job":
        print(getattr(build_engine(cfg), a.name)() or "완료")
    elif a.cmd == "status":
        st = State(cfg["state_dir"])
        print(json.dumps({k: st[k] for k in ("regime", "halted", "positions", "pending_entries", "pending_exits",
                                             "peak_equity", "day_start", "blocklist")}, ensure_ascii=False, indent=2))
    elif a.cmd == "resume":
        if not a.confirm:
            print("정지 원인을 점검했다면 --confirm 을 붙여 다시 실행하세요.")
            return 1
        build_engine(cfg).resume()
    elif a.cmd == "backtest":
        from .backtest import format_report, walk_forward
        u = cfg["universe"]
        if a.demo:
            data = {t: synthetic(2200, seed=i + 1) for i, t in enumerate(u["tickers"])}
            proxy = data[u["regime_proxy"]] if u["regime_proxy"] in data else synthetic(2200, seed=99)
            cfg["backtest"]["start"] = str(proxy.index[0].date())
            print("⚠ DEMO: 가상 데이터입니다. 아래 숫자는 성과가 아니라 코드 동작 확인용입니다.\n")
        else:
            cache = str(Path(cfg["state_dir"]) / "cache")
            s = (datetime.fromisoformat(cfg["backtest"]["start"]) - timedelta(days=400)).date().isoformat()
            data = {t: load_daily(t, s, cache_dir=cache) for t in u["tickers"]}
            proxy = data[u["regime_proxy"]] if u["regime_proxy"] in data else load_daily(u["regime_proxy"], s, cache_dir=cache)
        wf = walk_forward(data, proxy, cfg)
        rep = format_report(wf)
        out = Path(cfg["state_dir"]) / f"exam_report{'_demo' if a.demo else ''}.md"
        out.write_text(rep, encoding="utf-8")
        print(rep, f"\n\n저장: {out}", sep="")
    elif a.cmd == "intraday":
        from .realtime.cli import run_intraday
        run_intraday(cfg, demo=a.demo, replay=a.replay)
    elif a.cmd == "review":
        from .realtime.cli import run_review
        print(run_review(cfg, a.day, a.fit))
    return 0


if __name__ == "__main__":
    sys.exit(main())
