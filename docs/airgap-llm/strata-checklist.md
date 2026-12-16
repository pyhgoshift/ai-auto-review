# Strata + Qwen4 전환 체크리스트 (이 문서만 보고 끝까지 진행)

> USB는 **E:** 드라이브라고 가정합니다. 다르면 명령의 `E:`만 바꾸세요.
> 명령은 **시작 메뉴 → "PowerShell" 입력 → Windows PowerShell** 창에 한 덩어리씩 붙여 넣고 Enter.
> 막히면 그 화면을 사진으로 보내 주세요.

---

## A. 인터넷 PC — 반입 묶음 만들기 (1회, 약 29.6 GB)

- [ ] **A1. USB 포맷** (안의 자료가 지워집니다): 파일 탐색기 → USB 우클릭 → **포맷** → 파일 시스템 **exFAT** → 시작. 용량 **32 GB 이상**.
- [ ] **A2. 받기 스크립트 내려받기** — PowerShell에 붙여 넣기:
```
curl.exe -L -o E:\download-strata-bundle.ps1 https://raw.githubusercontent.com/pyhgoshift/ai-auto-review/claude/air-gapped-llm-deployment-sjrycv/scripts/airgap/download-strata-bundle.ps1
```
  (`curl.exe`가 없다고 나오면: 위 `https://...ps1` 주소를 브라우저로 열기 → Ctrl+S → 파일 형식 "모든 파일", 이름 `download-strata-bundle.ps1`로 E:\ 에 저장)
- [ ] **A3. 전부 받기** — 붙여 넣기 (수십 분~수 시간):
```
powershell -ExecutionPolicy Bypass -File E:\download-strata-bundle.ps1 -Root E:\STRATA-BUNDLE
```
- [ ] **A4.** 마지막에 초록색 **`ALL REQUIRED FILES OK`** 확인. 끊기거나 빨간 글씨면 **A3만 다시** 실행(이어 받기).
- [ ] **A5.** `E:\STRATA-BUNDLE` 안에 `1-app`, `2-engine`, `3-model`, `4-extra`, `cleanup-old-llm.ps1`, `download-strata-bundle.ps1`, `README-strata-qwen4-setup.md`, `CHECKLIST-strata.md` 가 있으면 USB를 뽑아 반입.

---

## B. 폐쇄망 PC — Strata 설치 (기존 Ollama·AnythingLLM은 아직 그대로)

- [ ] **B1. 반입 파일 검사** — 붙여 넣기 → 초록색 `ALL REQUIRED FILES OK` 확인:
```
powershell -ExecutionPolicy Bypass -File E:\STRATA-BUNDLE\download-strata-bundle.ps1 -Root E:\STRATA-BUNDLE -VerifyOnly
```
- [ ] **B2. 차단 표시 해제 + 모델 복사** — 붙여 넣기 (10~20분, 마지막 줄에 모델 폴더 경로가 나옴 → **메모**):
```
Get-ChildItem -Recurse E:\STRATA-BUNDLE | Unblock-File
$models = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Strata\Models'
robocopy E:\STRATA-BUNDLE\3-model\qwen4-35b-a3b "$models\qwen4-35b-a3b" /E /NJH /NP
Write-Host "모델 폴더: $models"
```
  모델 폴더 메모: ________________________________
- [ ] **B3. 기존 프로그램 끄기**: AnythingLLM 창 닫기, Claude Code 창 닫기, 그리고 붙여 넣기:
```
Get-Process ollama* -ErrorAction SilentlyContinue | Stop-Process -Force
```
- [ ] **B4. Strata 설치**: `E:\STRATA-BUNDLE\1-app\Strata-0.2.32-windows-x64-setup.exe` 더블클릭 → "Windows의 PC 보호" 창이 뜨면 **추가 정보 → 실행** → 끝까지 진행(관리자 권한 불필요).
- [ ] **B5. 엔진 설치**: Strata 첫 화면에서 **Download는 누르지 않음** → **I already have the file** → `E:\STRATA-BUNDLE\2-engine\strata-engine-0.1.81-windows-x86_64-cuda-cuda13.tar.gz` 선택.
- [ ] **B6. 모델 등록**: **Models** 화면 → **Qwen4-35B-A3B** → **Compact** → 저장 폴더(storage folder)를 **B2에서 메모한 폴더**로 지정 → 설치 버튼.
  - 정상: "already downloaded" → 파일 검사·변환(수 분~20분).
  - **다운로드 진행률이 올라가면 즉시 취소** → 화면에 보이는 폴더 경로를 사진으로 보내 주세요.
- [ ] **B7. 실행 설정** (메뉴 이름은 조금 다를 수 있음): Context **64K**(65536) · MTP **On** · Pictures(그림) **Off** · Concurrent requests(동시 요청) **1** → **Load**.
- [ ] **B8. 시험**: 채팅에 `회의록 작성 요령을 5줄로 알려줘` 를 **두 번** 입력. 두 번째 답의 속도·품질 화면을 사진으로 전송.
- [ ] **B9. 에이전트 안전 모드**: 채팅 위 **Mode = Manual** 확인 (Bypass 절대 사용 안 함).

---

## C. 폐쇄망 PC — 연결 (Strata 모델이 Load된 상태에서)

- [ ] **C1. 모델 id 확인** — 붙여 넣기 → 나온 글자를 **메모**:
```
(Invoke-RestMethod http://127.0.0.1:8080/v1/models).data.id
```
  모델 id: ________________________________  (오류가 나면 Strata 설정 화면의 서버 주소를 사진으로 전송)
- [ ] **C2. Ollama 다시 켜기**(문서 검색용 bge-m3): 시작 메뉴 → **Ollama** 실행 (작업 표시줄에 아이콘 생김).
- [ ] **C3. AnythingLLM 연결**: AnythingLLM → 왼쪽 아래 **설정(렌치)** → **AI 제공자 → LLM** → 제공자 **Generic OpenAI** 선택 후 입력 → **저장**

| 칸 | 입력값 |
|---|---|
| Base URL | `http://127.0.0.1:8080/v1` |
| API Key | `local` |
| Chat Model Name | C1에서 메모한 모델 id |
| Token context window | `65536` |
| Max Tokens | `4096` |

- [ ] **C4. 임베더 확인만**: 설정 → **AI 제공자 → 임베더** 가 **Ollama / `bge-m3:latest`** 인지 확인 (바꾸지 않음).
- [ ] **C5. 워크스페이스마다**: 왼쪽 워크스페이스 이름 옆 **톱니바퀴 → 채팅 설정 → 워크스페이스 LLM 제공자 = 시스템 기본값** → 저장. (워크스페이스 수만큼 반복)
- [ ] **C6. 문서 질문 시험**: 문서가 들어 있는 워크스페이스에서 그 문서 내용을 질문 → 답 아래 **인용(Citations)** 이 보이면 성공.
- [ ] **C7. (선택) Claude Code 실행 파일 자동 생성** — 붙여 넣기 → 바탕화면에 `claude-strata.bat` 생김 → 더블클릭으로 실행:
```
$id = @((Invoke-RestMethod http://127.0.0.1:8080/v1/models).data)[0].id
$bat = @"
@echo off
set ANTHROPIC_BASE_URL=http://127.0.0.1:8080
set ANTHROPIC_AUTH_TOKEN=local
set ANTHROPIC_MODEL=$id
set ANTHROPIC_SMALL_FAST_MODEL=$id
set ANTHROPIC_DEFAULT_SONNET_MODEL=$id
set ANTHROPIC_DEFAULT_OPUS_MODEL=$id
set ANTHROPIC_DEFAULT_HAIKU_MODEL=$id
set CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
set DISABLE_AUTOUPDATER=1
set DISABLE_TELEMETRY=1
set CLAUDE_CODE_MAX_CONTEXT_TOKENS=65536
set CLAUDE_CODE_MAX_OUTPUT_TOKENS=8192
cd /d %USERPROFILE%\Documents
claude
"@
Set-Content -Path (Join-Path ([Environment]::GetFolderPath('Desktop')) 'claude-strata.bat') -Value $bat -Encoding ASCII
Write-Host "만든 파일: 바탕화면\claude-strata.bat  (모델: $id)"
```

---

## D. 며칠 사용 후 — 옛것 정리 (로컬 AI가 실행, 사람은 승인)

- [ ] **D1.** AnythingLLM에서 따로 보관할 대화가 있으면 미리 내보내기(복사·저장).
- [ ] **D2.** Strata 모델 **Load** 상태 + Ollama **켜짐** 확인.
- [ ] **D3. 정리 스크립트 복사** — 붙여 넣기:
```
New-Item -ItemType Directory -Force C:\Strata-tools | Out-Null
Copy-Item E:\STRATA-BUNDLE\cleanup-old-llm.ps1 C:\Strata-tools\ -Force
Unblock-File C:\Strata-tools\cleanup-old-llm.ps1
```
- [ ] **D4.** Strata에서 **새 채팅**(Mode = Manual) → 아래 지시문을 **그대로** 붙여 넣기:
```
C:\Strata-tools\cleanup-old-llm.ps1 파일을 먼저 읽고, 무엇을 지우고 무엇을 남기는지 한국어 표로 요약해.
그다음 PowerShell 명령
powershell -ExecutionPolicy Bypass -File "C:\Strata-tools\cleanup-old-llm.ps1"
을 실행해서(점검만, 아무것도 안 지움) 결과를 [del], [keep], [STOP], [warn] 별로 정리해 보여줘.
[STOP]이 있으면 원인과 해결 방법만 설명하고 멈춰.
내가 "진행"이라고 답하면 같은 명령 끝에 -Apply 를 붙여 한 번만 실행하고, 끝나면 로그를 요약해.
이 스크립트 말고 다른 삭제 명령(Remove-Item, del, rmdir, ollama rm 등)은 절대 직접 실행하지 마.
```
- [ ] **D5.** Approve/Deny 카드가 뜨면 **명령이 위의 `powershell ... cleanup-old-llm.ps1` 인지** 보고 Approve. 다른 명령이면 **Deny**.
- [ ] **D6.** 점검 표 확인: `[STOP]` 없음 · 지울 것 = Ollama 모델 5개(qwen3.5-9b, qwen3.6-35b-a3b, exaone-3.5-7.8b, gemma-4-26b-a4b, qwen3-embedding-0.6b) + OLLAMA/ANTHROPIC 변수 + 예전 폴더(경로·용량 확인) → 채팅에 **`진행`** 입력 → `-Apply` 명령 Approve.
  - 에이전트가 엉뚱하게 굴면 직접: 위 PowerShell 명령을 붙여 넣어 점검 → 확인 후 같은 명령 끝에 ` -Apply` 를 붙여 실행.
- [ ] **D7. Ollama 재시작** — 붙여 넣은 뒤 시작 메뉴에서 Ollama 다시 실행:
```
Get-Process ollama* -ErrorAction SilentlyContinue | Stop-Process -Force
```
- [ ] **D8. 최종 확인** — 붙여 넣기 → `bge-m3:latest` **한 줄만** 남아 있으면 완료. 이어서 AnythingLLM 문서 질문 한 번 더 시험.
```
ollama list
```

---

## E. 계속 지킬 것
- [ ] **USB 묶음 보관**(재설치 원본) · 잘 되면 **업데이트 안 함**(폐쇄망은 재반입 필요)
- [ ] Strata 사용 중 큰 프로그램 동시 실행 자제(RAM 32 GB 빠듯) · 문서 대량 업로드는 대화 안 할 때
- [ ] 업무 사용 전 Qwen4 모델 이용 조건 확인(Hugging Face `Qwen/Qwen4-35B-A3B` 모델 카드 — 인터넷 PC에서)

## 문제 생기면
| 증상 | 할 일 |
|---|---|
| B5·B7에서 엔진·실행 오류 | `E:\STRATA-BUNDLE\4-extra\vc_redist.x64.exe` 설치 → Strata 재시작. 그래도 안 되면 B5를 `2-engine\backup-cuda12\...cuda12.tar.gz` 로 다시 |
| 매우 느림 / "drive" 표시 | 다른 프로그램 종료 → B7의 Context를 **32K**로 → 다시 Load |
| B6에서 다운로드 시작 | 즉시 취소 → 화면 사진 전송 |
| D 이전에 예전으로 되돌리기 | AnythingLLM 설정 → LLM 제공자를 **Ollama**로, 모델 `qwen3.5-9b:latest` 선택 → 저장 |
