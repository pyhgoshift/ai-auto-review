# Strata + Qwen4 전환 한 장 체크리스트

> 상세 설명: `README-strata-qwen4-setup.md` (괄호 안 숫자 = 해당 장)  ·  막히면 화면 사진 전송

## A. 인터넷 PC (반입 준비) — 1회
- [ ] USB를 **exFAT**로 포맷, 여유 공간 **32 GB 이상**
- [ ] 시작 메뉴 → **PowerShell** 열기 → 아래 2줄을 한 줄씩 붙여 넣고 Enter (USB가 E:일 때)
```
curl.exe -L -o E:\download-strata-bundle.ps1 https://raw.githubusercontent.com/pyhgoshift/ai-auto-review/claude/air-gapped-llm-deployment-sjrycv/scripts/airgap/download-strata-bundle.ps1
powershell -ExecutionPolicy Bypass -File E:\download-strata-bundle.ps1 -Root E:\STRATA-BUNDLE
```
- [ ] 초록색 **`ALL REQUIRED FILES OK`** 확인 (끊기면 같은 명령 재실행)
- [ ] 폴더 확인: `1-app` · `2-engine` · `3-model\qwen4-35b-a3b` · `4-extra` · `cleanup-old-llm.ps1` · 안내서

## B. 폐쇄망 PC 설치 (기존 것은 그대로 둠, 3장)
- [ ] 검사: `...download-strata-bundle.ps1 -Root E:\STRATA-BUNDLE -VerifyOnly` → `OK`
- [ ] 차단 해제: `Get-ChildItem -Recurse E:\STRATA-BUNDLE | Unblock-File`
- [ ] `문서\Strata\Models` 폴더 만들기
- [ ] `3-model\qwen4-35b-a3b` **폴더째** `Models` 안에 복사 (약 28 GB)
- [ ] Ollama·AnythingLLM·Claude Code 종료
- [ ] `1-app\Strata-0.2.32-windows-x64-setup.exe` 설치 (보호 창 → 추가 정보 → 실행)
- [ ] 엔진: Download 말고 **I already have the file** → `2-engine\...cuda13.tar.gz`
- [ ] Models → **Qwen4-35B-A3B → Compact**, 폴더 `문서\Strata\Models` → "already downloaded" 확인
      (다운로드가 시작되면 취소 → 폴더 위치 확인)
- [ ] 설정: Context **64K** · MTP **켜기** · 동시 요청 **1** → **Load**
- [ ] 한국어 시험 질문 → 두 번째 질문부터 속도 확인 (사진 전송)
- [ ] 에이전트 Mode **Manual** 확인 (Bypass 금지)

## C. 연결 (4·5장)
- [ ] 브라우저 `http://127.0.0.1:8080/v1/models` → 모델 **id** 메모: ______________
- [ ] AnythingLLM → LLM: **Generic OpenAI** · `http://127.0.0.1:8080/v1` · Key `local` · 모델 id · 65536 · Max 4096
- [ ] 임베더는 **Ollama `bge-m3:latest` 그대로** (바꾸지 않음)
- [ ] 워크스페이스마다 LLM → **시스템 기본값**
- [ ] 문서 질문 시험 → 근거 문서(Citations) 표시 확인
- [ ] (선택) 바탕화면 `claude-strata.bat` 만들기 → Claude Code 실행 시험

## D. 며칠 사용 후 정리 — 로컬 AI가 실행, 사람은 승인 (6장)
- [ ] AnythingLLM에서 보관할 대화 내보내기
- [ ] Strata 모델 Load + Ollama 켜 두기
- [ ] `cleanup-old-llm.ps1` → `문서\Strata\` 복사
- [ ] Strata 채팅(Manual)에 정리 지시문 붙여 넣기 → **점검 결과 표** 확인
- [ ] `[STOP]` 없음 · 지울 목록(모델 5개, 변수, 예전 폴더 경로·용량) 확인 → **"진행"**
- [ ] 명령 카드 내용이 점검/`-Apply` 두 가지뿐인지 보고 Approve
- [ ] Ollama 재시작 → AnythingLLM 문서 질문 재시험
- [ ] `ollama list`에 **bge-m3만** 남았는지 확인

## E. 끝까지 지킬 것
- [ ] **USB 묶음 보관** (재설치 원본)
- [ ] 잘 되면 **업데이트하지 않기** (폐쇄망에선 재반입 필요)
- [ ] Strata 사용 중 큰 프로그램 동시 실행 자제 (RAM 32 GB 빠듯)
- [ ] 문서 대량 색인은 대화 안 할 때
- [ ] Qwen4 모델 카드의 이용 조건 확인 (업무용)

| 문제 | 바로 할 일 |
|---|---|
| 엔진·실행 오류 | `4-extra\vc_redist.x64.exe` 설치 → 안 되면 `backup-cuda12` 엔진 |
| 매우 느림("drive" 표시) | 다른 프로그램 종료 → Context 32K → 다시 Load |
| 정리 전 되돌리기 | AnythingLLM LLM 제공자를 다시 Ollama로 |
