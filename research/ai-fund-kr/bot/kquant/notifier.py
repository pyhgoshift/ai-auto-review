"""텔레그램 알림. 설정이 없으면 콘솔에만 출력한다. 비밀값은 절대 메시지에 넣지 않는다."""
from __future__ import annotations

import logging
import os

import requests

log = logging.getLogger("kquant")


class Notifier:
    def __init__(self, session: requests.Session | None = None):
        self.token = os.environ.get("TELEGRAM_BOT_TOKEN", "")
        self.chat = os.environ.get("TELEGRAM_CHAT_ID", "")
        self.s = session or requests.Session()
        self.sent: list[str] = []   # 테스트·감사용

    def send(self, text: str, level: str = "INFO") -> None:
        msg = f"[kquant/{level}] {text}"
        self.sent.append(msg)
        log.info(msg)
        if not (self.token and self.chat):
            return
        try:
            self.s.post(f"https://api.telegram.org/bot{self.token}/sendMessage",
                        json={"chat_id": self.chat, "text": msg[:4000]}, timeout=10)
        except requests.RequestException as e:   # 알림 실패가 매매를 멈추게 하지 않음
            log.warning("텔레그램 전송 실패: %s", type(e).__name__)
