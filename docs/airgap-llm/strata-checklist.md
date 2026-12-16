# Strata + Qwen4 전환 체크리스트 (이 문서만 보고 끝까지 진행)

> USB는 **F:** 드라이브 기준입니다. 다른 PC에서 문자가 다르면 메모장 Ctrl+H로 `F:\` 를 바꾸세요.
> 명령은 **시작 메뉴 → "PowerShell" 입력 → Windows PowerShell** 창에 한 덩어리씩 붙여 넣고 Enter.
> 막히면 그 화면을 사진으로 보내 주세요.

---

## A. 인터넷 PC — 반입 묶음 만들기 (1회, 약 29.6 GB)

- [ ] **A1. USB 포맷** (안의 자료가 지워집니다): 파일 탐색기 → USB 우클릭 → **포맷** → 파일 시스템 **exFAT** → 시작. 용량 **32 GB 이상**.
- [ ] **A2. 받기 스크립트 내려받기** — PowerShell에 붙여 넣기:
```
curl.exe -L -o F:\download-strata-bundle.ps1 https://raw.githubusercontent.com/pyhgoshift/ai-auto-review/claude/air-gapped-llm-deployment-sjrycv/scripts/airgap/download-strata-bundle.ps1
```
  (`curl.exe`가 없다고 나오면: 위 `https://...ps1` 주소를 브라우저로 열기 → Ctrl+S → 파일 형식 "모든 파일", 이름 `download-strata-bundle.ps1`로 F:\ 에 저장)
- [ ] **A3. 전부 받기** — 붙여 넣기 (수십 분~수 시간):
```
powershell -ExecutionPolicy Bypass -File F:\download-strata-bundle.ps1 -Root F:\STRATA-BUNDLE
```
- [ ] **A4.** 마지막에 초록색 **`ALL REQUIRED FILES OK`** 확인. 끊기거나 빨간 글씨면 **A3만 다시** 실행(이어 받기).
- [ ] **A4-1. 보험 파일 1개 추가 (브라우저)**: 아래 주소를 브라우저에 붙여 넣으면 `MicrosoftEdgeWebView2RuntimeInstallerX64.exe`(약 180 MB)가 받아집니다 → `F:\STRATA-BUNDLE\4-extra` 폴더로 옮기기. (Strata 화면 표시에 필요한 MS 부품. 보통 Windows 11에 이미 있지만 없으면 폐쇄망에서 구할 방법이 없음)
  `https://go.microsoft.com/fwlink/?linkid=2124701`
- [ ] **A4-2.** `F:\STRATA-BUNDLE\4-extra` 안에 `vc_redist.x64.exe` 와 위 WebView2 파일 **두 개가 있는지** 확인. `vc_redist.x64.exe`가 없으면 `https://aka.ms/vs/17/release/vc_redist.x64.exe` 를 브라우저로 받아 같은 폴더에 넣기.
- [ ] **A5.** `F:\STRATA-BUNDLE` 안에 `1-app`, `2-engine`, `3-model`, `4-extra`, `5-q4-lite`, `cleanup-old-llm.ps1`, `download-strata-bundle.ps1`, `README-strata-qwen4-setup.md`, `CHECKLIST-strata.md` 가 있으면 USB를 뽑아 반입.

---

## B. 폐쇄망 PC — Strata 설치 (기존 Ollama·AnythingLLM은 아직 그대로)

- [ ] **B0. 사전 점검 (인터넷 없이 막힐 곳 미리 확인)** — 붙여 넣기 → `[주의]` 줄이 있으면 그 줄의 안내대로 먼저 조치(모르겠으면 사진 전송):
```
$wv = (Get-ItemProperty 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}','HKCU:\SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}' -ErrorAction SilentlyContinue | Select-Object -First 1).pv
if ($wv) { "[OK]   WebView2 $wv (Strata 화면 표시용)" } else { "[주의] WebView2 없음 -> F:\STRATA-BUNDLE\4-extra\MicrosoftEdgeWebView2RuntimeInstallerX64.exe 먼저 설치" }
$vc = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64' -ErrorAction SilentlyContinue).Version
if ($vc) { "[OK]   VC++ 런타임 $vc" } else { "[주의] VC++ 런타임 없음 -> F:\STRATA-BUNDLE\4-extra\vc_redist.x64.exe 설치" }
$smi = & nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader 2>$null
if ($smi) { "[OK]   GPU $smi" } else { "[주의] nvidia-smi 실행 안 됨 -> 사진 전송" }
$port = Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($port) { "[주의] 8080 포트를 " + (Get-Process -Id $port.OwningProcess).ProcessName + " 가 사용 중 -> 사진 전송" } else { "[OK]   8080 포트 비어 있음" }
$docs = [Environment]::GetFolderPath('MyDocuments')
if ($docs -match 'OneDrive' -or $docs.StartsWith('\\')) { "[주의] 문서 폴더가 $docs (OneDrive/네트워크) -> 사진 전송" } else { "[OK]   문서 폴더 $docs" }
$free = [math]::Round((Get-PSDrive C).Free / 1GB)
if ($free -ge 70) { "[OK]   C: 여유 $free GB" } else { "[주의] C: 여유 $free GB (70 GB 이상 필요) -> 공간 확보" }
$gp = Get-ExecutionPolicy -List | Where-Object { $_.Scope -in 'MachinePolicy','UserPolicy' -and $_.ExecutionPolicy -in 'AllSigned','Restricted' }
if ($gp) { "[주의] 회사 정책이 스크립트 실행을 막음 -> B1은 '대체 명령' 사용" } else { "[OK]   스크립트 실행 가능" }
```
- [ ] **B1. 반입 파일 검사** — 붙여 넣기 → 초록색 `ALL REQUIRED FILES OK` 확인:
```
powershell -ExecutionPolicy Bypass -File F:\STRATA-BUNDLE\download-strata-bundle.ps1 -Root F:\STRATA-BUNDLE -VerifyOnly
```
  B0에서 "스크립트 실행을 막음"이 나왔거나 위 명령이 보안 오류로 안 되면 **대체 명령**(스크립트 없이 같은 검사, 모든 줄이 `OK`면 통과):
```
Get-Content F:\STRATA-BUNDLE\SHA256SUMS.txt | ForEach-Object { $h, $f = $_ -split '  ', 2; $path = Join-Path F:\STRATA-BUNDLE $f; $ok = (Test-Path -LiteralPath $path) -and ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLower() -eq $h); "{0}  {1}" -f $(if ($ok) { 'OK  ' } else { 'FAIL' }), $f }
```
- [ ] **B2. 차단 표시 해제 + 모델 복사** — 붙여 넣기 (10~20분):
```
Get-ChildItem -Recurse F:\STRATA-BUNDLE | Unblock-File
$models = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Strata\Models'
robocopy F:\STRATA-BUNDLE\3-model\qwen4-35b-a3b "$models\qwen4-35b-a3b" /E /NJH /NP
Write-Host "모델 폴더: $models"
```
  이 폴더(`문서\Strata\Models`)는 **Strata가 처음 켜질 때 기본으로 쓰는 모델 폴더와 같은 곳**입니다(Strata 코드로 확인). 그래서 앱에서 폴더를 따로 고를 필요가 없습니다.
- [ ] **B3. 기존 프로그램 끄기**: AnythingLLM 창 닫기, Claude Code 창 닫기, 그리고 붙여 넣기:
```
Get-Process ollama* -ErrorAction SilentlyContinue | Stop-Process -Force
```
- [ ] **B4. Strata 설치**: `F:\STRATA-BUNDLE\1-app\Strata-0.2.32-windows-x64-setup.exe` 더블클릭 → "Windows의 PC 보호" 창이 뜨면 **추가 정보 → 실행** → 끝까지 진행(관리자 권한 불필요). 처음 언어 선택이 나오면 **한국어**.
  - 백신이 파일을 막으면 그 화면을 사진으로 전송(보안 담당자 예외 등록이 필요할 수 있음).
- [ ] **B5. 엔진 설치**: 인터넷이 없어서 첫 화면에 "다운로드 목록을 읽지 못해…"라는 문구와 **다시 시도** 버튼이 보이는 것이 정상입니다.
  → **`Choose a downloaded file…`**(영문 그대로 표시됨) 또는 **`I already have the file…`** 버튼 → `F:\STRATA-BUNDLE\2-engine\strata-engine-0.1.81-windows-x86_64-cuda-cuda13.tar.gz` 선택 → "엔진이 준비되었습니다." 확인.
  - **"엔진 없이 계속"은 누르지 않습니다.**
  - 이 오프라인 설치는 Strata가 원래 지원하는 방식입니다(파일 안의 서명으로 검사하므로 인터넷이 필요 없음).
- [ ] **B5-1. Qwen4 전용 엔진 설치 (필수, 2026-12-16 추가)**: Strata 0.2.32에서 Qwen4-35B-A3B는 기본 엔진 외에 **전용 엔진(strata-q4-lite)**이 따로 필요합니다. 첫 화면 카드는 기본 엔진만 설치하므로, 이것을 빼먹으면 B6에서 `The engine for Qwen Qwen4-35B-A3B could not be installed … could not connect to github.com` 오류가 납니다.
  → Strata 창을 닫고 `F:\STRATA-BUNDLE\5-q4-lite\install-q4-lite-engine.bat` **더블클릭** → `[OK] Qwen4-35B-A3B engine installed.` 확인 → 아무 키나 눌러 창 닫기 → Strata 다시 실행.
  - 파란 "Windows의 PC 보호" 창이 뜨면 **추가 정보 → 실행**.
  - `[FAIL]` 이면 그 창을 사진으로 전송. (CUDA 13 패키지가 실패하면 CUDA 12 예비 패키지를 자동으로 시도합니다.)
- [ ] **B6. 모델 등록**: **모델** 화면 → **Qwen4-35B-A3B** → **Compact** → 설치/준비 버튼. **모델 폴더는 바꾸지 않습니다(기본값 그대로).**
  - 정상: 파일이 이미 있다고 인식 → 파일 검사·변환(수 분~20분). 변환에 필요한 Python 부품은 앱에 들어 있어 인터넷이 필요 없습니다.
  - **다운로드 진행률이 올라가거나 네트워크 오류가 나면** 즉시 취소 → 붙여 넣기(Strata가 원하는 폴더를 찾아 파일을 그리로 옮김) → B6 다시:
```
$models = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'Strata\Models'
$part = Get-ChildItem $env:USERPROFILE, $env:LOCALAPPDATA -Recurse -Filter 'Qwen4-35B-A3B-*.part' -ErrorAction SilentlyContinue | Select-Object -First 1
if ($part) { $dst = $part.DirectoryName; Remove-Item "$dst\*.part" -Force; robocopy "$models\qwen4-35b-a3b" $dst /E /MOVE /NJH /NP; "옮긴 곳: $dst" } else { "찾지 못함 -> 앱 화면과 이 결과를 사진으로 전송" }
```
- [ ] **B7. 실행 설정** → **불러오기(Load)**: 컨텍스트 **64K**(65536) · 초안 레이어(MTP) **켜기/자동** · 사진 인식 **끄기** · 동시 요청 수 **1**.
- [ ] **B8. 시험**: 채팅에 `회의록 작성 요령을 5줄로 알려줘` 를 **두 번** 입력. 두 번째 답의 속도·품질 화면을 사진으로 전송.
- [ ] **B9. 에이전트 안전 모드**: 채팅 위 **모드 = 수동(Manual)** 확인 ("권한 확인 건너뛰기(Bypass)"는 절대 사용 안 함).

---

## C. 폐쇄망 PC — 연결 (Strata 모델이 Load된 상태에서)

- [ ] **C1. 모델 id 확인** — 붙여 넣기 → 나온 글자를 **메모**:
```
(Invoke-RestMethod http://127.0.0.1:47831/v1/models).data.id
```
  모델 id: ________________________________  (오류가 나면 Strata 설정 화면의 서버 주소를 사진으로 전송)
- [ ] **C2. Ollama 다시 켜기**(문서 검색용 bge-m3): 시작 메뉴 → **Ollama** 실행 (작업 표시줄에 아이콘 생김).
- [ ] **C3. AnythingLLM 연결**: AnythingLLM → 왼쪽 아래 **설정(렌치)** → **AI 제공자 → LLM** → 제공자 **Generic OpenAI** 선택 후 입력 → **저장**

| 칸 | 입력값 |
|---|---|
| Base URL | `http://127.0.0.1:47831/v1` |
| API Key | `local` |
| Chat Model Name | C1에서 메모한 모델 id |
| Token context window | `65536` |
| Max Tokens | `4096` |

- [ ] **C4. 임베더 확인만**: 설정 → **AI 제공자 → 임베더** 가 **Ollama / `bge-m3:latest`** 인지 확인 (바꾸지 않음).
- [ ] **C5. 워크스페이스마다**: 왼쪽 워크스페이스 이름 옆 **톱니바퀴 → 채팅 설정 → 워크스페이스 LLM 제공자 = 시스템 기본값** → 저장. (워크스페이스 수만큼 반복)
- [ ] **C6. 문서 질문 시험**: 문서가 들어 있는 워크스페이스에서 그 문서 내용을 질문 → 답 아래 **인용(Citations)** 이 보이면 성공.
- [ ] **C7. (선택) Claude Code 실행 파일 자동 생성** — 붙여 넣기 → 바탕화면에 `claude-strata.bat` 생김 → 더블클릭으로 실행:
```
$id = @((Invoke-RestMethod http://127.0.0.1:47831/v1/models).data)[0].id
$bat = @"
@echo off
set ANTHROPIC_BASE_URL=http://127.0.0.1:47831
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
Copy-Item F:\STRATA-BUNDLE\cleanup-old-llm.ps1 C:\Strata-tools\ -Force
Unblock-File C:\Strata-tools\cleanup-old-llm.ps1
```
  - B0에서 "회사 정책이 스크립트 실행을 막음"이 나왔다면 D4~D6의 스크립트도 막힙니다. 그때는 D를 시작하기 전에 사진을 보내 주세요(스크립트 없이 하는 정리 명령을 따로 드립니다).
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
| Strata 창이 안 뜨거나 하얗게 나옴 | `4-extra\MicrosoftEdgeWebView2RuntimeInstallerX64.exe` 설치 → Strata 다시 실행 |
| B5·B7에서 엔진·실행 오류 | `F:\STRATA-BUNDLE\4-extra\vc_redist.x64.exe` 설치 → Strata 재시작. 그래도 안 되면 B5를 `2-engine\backup-cuda12\...cuda12.tar.gz` 로 다시 |
| 매우 느림 / "drive" 표시 | 다른 프로그램 종료 → B7의 Context를 **32K**로 → 다시 Load |
| B6에서 다운로드 시작 | 즉시 취소 → 화면 사진 전송 |
| D 이전에 예전으로 되돌리기 | AnythingLLM 설정 → LLM 제공자를 **Ollama**로, 모델 `qwen3.5-9b:latest` 선택 → 저장 |
