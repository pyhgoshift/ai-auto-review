#!/usr/bin/env python3
"""PreToolUse 훅: 사용자 승인 전에는 실전 매매로 전환하는 변경을 막는다.

Claude Code가 Edit/Write/Bash를 실행하기 직전에 호출된다.
- 실전 API 도메인(openapi.koreainvestment.com)이나 'mode: live' 같은 문자열이 들어가면 차단한다.
- 사용자가 직접 .claude/LIVE_APPROVED 파일을 만든 뒤에만 허용한다.
종료코드 2 = 차단(stderr 메시지가 Claude에게 전달됨), 0 = 허용.
"""
import json, os, re, sys

data = json.load(sys.stdin)
text = json.dumps(data.get("tool_input", {}), ensure_ascii=False)

LIVE_PATTERNS = [
    r"openapi\.koreainvestment\.com",          # KIS 실전 도메인 (모의는 openapivts)
    r"(?i)trading_mode\W{0,5}live",
    r"(?i)\bmode\s*[:=]\s*['\"]?live",
]
approved = os.path.exists(os.path.join(os.environ.get("CLAUDE_PROJECT_DIR", "."), ".claude", "LIVE_APPROVED"))

if "LIVE_APPROVED" in text:
    print("차단: 승인 파일은 사람만 만들고 지울 수 있습니다.", file=sys.stderr)
    sys.exit(2)
if not approved and any(re.search(p, text) for p in LIVE_PATTERNS):
    print("차단: 실전 매매 전환은 30거래일 모의매매 후 사용자가 직접 승인해야 합니다. "
          "(.claude/LIVE_APPROVED 파일은 사람만 만든다)", file=sys.stderr)
    sys.exit(2)
sys.exit(0)
