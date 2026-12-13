"""설정 로딩과 실전 전환 안전장치."""
from __future__ import annotations

import copy
import os
from pathlib import Path

import yaml

try:
    from dotenv import load_dotenv
except ImportError:  # python-dotenv 미설치여도 동작
    def load_dotenv(*_a, **_k):
        return False

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "config.example.yaml"


def _deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(path: str | os.PathLike | None = None) -> dict:
    """config.example.yaml 기본값 위에 사용자 config.yaml을 덮어쓴다."""
    load_dotenv(ROOT / ".env")
    cfg = yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))
    p = Path(path) if path else ROOT / "config.yaml"
    if p.exists():
        cfg = _deep_merge(cfg, yaml.safe_load(p.read_text(encoding="utf-8")) or {})
    sd = Path(cfg["state_dir"])
    cfg["state_dir"] = str(sd if sd.is_absolute() else ROOT / sd)
    Path(cfg["state_dir"]).mkdir(parents=True, exist_ok=True)
    validate(cfg)
    return cfg


class ConfigError(SystemExit):
    pass


def validate(cfg: dict) -> None:
    r = cfg["risk"]
    if not 0 < r["risk_per_trade_pct"] <= r["max_trade_risk_pct"] <= 1.0:
        raise ConfigError("risk_per_trade_pct ≤ max_trade_risk_pct ≤ 1.0 이어야 합니다.")
    if cfg["mode"] not in ("paper", "kis_mock", "live"):
        raise ConfigError(f"알 수 없는 mode: {cfg['mode']}")
    rt = cfg.get("realtime", {})
    if rt and not rt.get("require_calibration", True) and cfg["mode"] != "paper":
        raise ConfigError("realtime.require_calibration=false 는 paper 모드에서만 허용됩니다.")
    if rt and not (0.5 < rt["enter_confidence"] < 1 and 0 < rt["kelly_mult"] <= 0.5):
        raise ConfigError("realtime.enter_confidence(0.5~1)·kelly_mult(≤0.5) 범위를 확인하세요.")
    if cfg["mode"] == "live":
        assert_live_approved()


def assert_live_approved() -> None:
    """실전 모드는 사람이 세 가지를 모두 해 둔 경우에만 허용한다.
    1) 환경변수 KQUANT_LIVE_APPROVED=yes  2) 프로젝트 루트의 LIVE_APPROVED 파일
    3) KIS_BASE_URL 이 모의투자(vts) 주소가 아님
    """
    url = os.environ.get("KIS_BASE_URL", "")
    ok = (
        os.environ.get("KQUANT_LIVE_APPROVED", "").lower() == "yes"
        and ((ROOT / "LIVE_APPROVED").exists() or (ROOT.parent / ".claude" / "LIVE_APPROVED").exists())
        and url and "vts" not in url
    )
    if not ok:
        raise ConfigError(
            "실전(live) 모드가 승인되지 않았습니다. 30거래일 모의매매와 go-live 체크리스트를 "
            "통과한 뒤 사람이 직접 KQUANT_LIVE_APPROVED=yes, LIVE_APPROVED 파일, 실전 KIS_BASE_URL을 설정하세요."
        )
