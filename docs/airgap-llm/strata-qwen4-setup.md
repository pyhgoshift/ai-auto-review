# Strata + Qwen4-35B-A3B 전면 개편 안내서 (폐쇄망 PC)

> 대상: HP Elite Tower 800 G9 · i7-13700 · RAM 32 GB · RTX 4060 8 GB · 드라이버 596.71 (`MY-PC.md`)
> 기준: Strata **0.2.32** (2026-12-15 배포), 엔진 0.1.81, Qwen4-35B-A3B **Compact v3**
> 모든 파일 크기·SHA-256은 2026-12-15에 GitHub 릴리스와 Strata 코드의 고정값으로 확인했습니다.
> **실제 작업은 `CHECKLIST-strata.md`(저장소: `strata-checklist.md`)만 보고 순서대로 하면 됩니다.** 이 문서는 이유와 배경 설명입니다.

## 1. 최종 구성 (모델 하나 + 문서 검색은 AnythingLLM 유지)

| 역할 | 이전 | 개편 후 |
|---|---|---|
| LLM 엔진 | Ollama | **Strata 엔진 (CUDA 13)** |
| 대화 모델 | 대화용 4개 (약 47 GB) | **Qwen4-35B-A3B Compact 하나** (약 28 GB) |
| 대화 창 (일반) | AnythingLLM | **Strata 데스크톱 앱의 채팅 창** |
| 대화 창 (문서 검색) | AnythingLLM + Ollama 모델 | **AnythingLLM 유지 → 두뇌만 Strata로 교체** |
| 문서 검색용 임베딩 | Ollama bge-m3 / qwen3-embedding | **Ollama bge-m3 하나만 유지** (0.6 GB) |
| 코드 에이전트 | Claude Code → Ollama | **Strata 앱 내장 에이전트**(파일 읽기·수정·명령 실행, 매번 승인) + 필요할 때 **Claude Code → Strata** |

- 답을 만드는 모델은 **Qwen4 하나(Strata)**입니다.
- AnythingLLM은 "문서 수백 개를 미리 색인해 두고 찾는" 기능 때문에 남깁니다. 문서 색인에 쓰던 **bge-m3를 그대로 쓰므로 이미 올려 둔 문서를 다시 색인할 필요가 없습니다.**
- Ollama는 bge-m3 전용으로만 남깁니다. 나머지 모델, 예전 설정, 예전 다운로드 폴더는 **로컬 AI 에이전트가 정리 스크립트를 실행해 자동으로 지웁니다**(5장).

### 왜 LM Studio가 아닌가

| 항목 | LM Studio | AnythingLLM | **Strata** |
|---|---|---|---|
| Qwen4-35B-A3B 실행 | GGUF(약 22 GB 이상)와 이를 지원하는 런타임이 필요합니다. 폐쇄망에서는 런타임 업데이트가 어렵습니다 | 엔진이 없어 Ollama 등에 의존합니다 | 전용 팩(.strata)을 지원합니다 |
| 8 GB 그래픽카드에서 MoE 처리 | 일반 llama.cpp 방식(전문가 층을 CPU로 넘김) | Ollama 방식(층 단위 분할) | 자주 쓰는 전문가만 그래픽카드에 두고 나머지는 RAM에서 처리. MTP로 생성 가속 |
| Claude Code 같은 에이전트 | 이전 대화를 재사용하는 기능이 약함 | 해당 없음 | **대화 캐시**: 같은 앞부분을 다시 읽지 않습니다(문서 실측: 28초 → 1초) |
| 코드 에이전트 내장 | 없음 | 일부(에이전트 기능) | 있음 |
| 문서 검색(RAG) | 일부 | **강함** | 에이전트가 파일을 직접 읽는 방식 |
| 소스 공개 | 비공개 | 공개 | 공개(MIT) |

→ 속도, 에이전트, 간결함을 함께 보면 **Strata 하나로 통일**하는 것이 이 PC에 가장 맞습니다. LM Studio를 넣으면 엔진이 둘이 되어 "컴팩트하게"라는 목표와 어긋납니다.

## 2. 인터넷 PC에서 받을 것 (총 약 29.6 GB)

| 폴더 | 파일 (USB에 저장될 이름) | 크기 | 용도 |
|---|---|---|---|
| `1-app` | `Strata-0.2.32-windows-x64-setup.exe` | 104.6 MB | 앱 설치 파일(관리자 권한 불필요) |
| `2-engine` | `strata-engine-0.1.81-windows-x86_64-cuda-cuda13.tar.gz` | 527 MB | 엔진(드라이버 580 이상, 이 PC는 596.71) |
| `2-engine\backup-cuda12` | `strata-engine-0.1.81-windows-x86_64-cuda-cuda12.tar.gz` | 785 MB | 예비 엔진(CUDA 13이 안 될 때만) |
| `3-model\qwen4-35b-a3b` | `Qwen4-35B-A3B-Compact.strata` | 15.26 GB | 모델 본체(원격 이름 `…-Compact-v3.strata`) |
| 〃 | `Qwen4-35B-A3B-PLE-Q4.gguf` | 11.52 GB | 단어별 보조 표(SSD에서 읽음) |
| 〃 | `Qwen4-35B-A3B-MTP.strata` | 375 MB | 생성 가속(원격 이름 `…-MTP-ptq-e45bb9529f2e.strata`) |
| 〃 | `Qwen4-35B-A3B-Vision.strata` | 893 MB | 그림 읽기(선택이지만 반입을 다시 하지 않도록 포함) |
| 〃 | `Qwen4-35B-A3B-Loop.safetensors` | 147 MB | 선택 기능(포함) |
| 〃`\tokenizer` | `tokenizer.json` 외 3개 | 13 MB | 토크나이저 |
| `4-extra` | `vc_redist.x64.exe` | 약 25 MB | 실행 오류 대비용 MS 런타임 |
| (맨 위) | `cleanup-old-llm.ps1`, `README-strata-qwen4-setup.md` | 작음 | 자동 정리 스크립트, 이 안내서 |

**받는 방법:**
1. USB(또는 외장 디스크)를 **exFAT 또는 NTFS**로 포맷합니다. FAT32는 4 GB 넘는 파일을 담지 못합니다. 여유 공간은 32 GB 이상이 필요합니다.
2. 인터넷 PC에서 PowerShell을 열고 아래 명령으로 스크립트를 USB에 받습니다.
   ```
   curl.exe -L -o E:\download-strata-bundle.ps1 https://raw.githubusercontent.com/pyhgoshift/ai-auto-review/claude/air-gapped-llm-deployment-sjrycv/scripts/airgap/download-strata-bundle.ps1
   ```
   `curl.exe`가 없다는 오류가 나면, 같은 주소를 브라우저로 열고 Ctrl+S → 파일 형식 "모든 파일"로 E:\에 저장합니다.
3. PowerShell을 열고 실행합니다. USB가 E:가 아니면 드라이브 문자를 바꾸세요.
   ```
   powershell -ExecutionPolicy Bypass -File E:\download-strata-bundle.ps1 -Root E:\STRATA-BUNDLE
   ```
4. 마지막에 **`ALL REQUIRED FILES OK`**(초록색)가 나오면 끝입니다. 중간에 끊기면 같은 명령을 다시 실행하세요. 받던 곳부터 이어서 받습니다.

## 3. 폐쇄망 PC에 설치 (기존 것은 아직 지우지 않습니다)

1. **USB 확인**: 폐쇄망 PC에 USB를 꽂고(E:라고 가정) PowerShell에서 실행합니다.
   ```
   powershell -ExecutionPolicy Bypass -File E:\STRATA-BUNDLE\download-strata-bundle.ps1 -Root E:\STRATA-BUNDLE -VerifyOnly
   ```
   `ALL REQUIRED FILES OK`가 나와야 합니다. 옮기는 중에 깨진 파일이 있는지 확인하는 단계입니다.
2. **다운로드 표시 해제**(인터넷에서 받은 파일이라 실행이 막히는 것을 방지):
   ```
   Get-ChildItem -Recurse E:\STRATA-BUNDLE | Unblock-File
   ```
3. **모델 폴더 만들기**: 파일 탐색기에서 `문서` 폴더를 열고 `Strata` → `Models` 폴더를 차례로 만듭니다.
   - 최종 경로: `C:\Users\<사용자이름>\Documents\Strata\Models` (체크리스트 **B2** 명령이 폴더 생성·복사를 한 번에 하고 실제 경로를 화면에 보여 줍니다)
4. **모델 복사**: `E:\STRATA-BUNDLE\3-model\` 안의 **`qwen4-35b-a3b` 폴더를 통째로** 3번의 `Models` 폴더 안에 복사합니다. 약 28 GB라서 10~20분 걸립니다.
   - 결과: `...\Documents\Strata\Models\qwen4-35b-a3b\Qwen4-35B-A3B-Compact.strata`
   - 결과: `...\Documents\Strata\Models\qwen4-35b-a3b\tokenizer\tokenizer.json`
5. **Ollama 종료**: 작업 표시줄 Ollama 아이콘 우클릭 → Quit. AnythingLLM과 Claude Code도 닫습니다. 그래픽카드 메모리와 RAM을 비우기 위해서입니다.
6. **앱 설치**: `E:\STRATA-BUNDLE\1-app\Strata-0.2.32-windows-x64-setup.exe`를 더블클릭합니다.
   - "Windows의 PC 보호" 창이 뜨면 **추가 정보 → 실행**을 누릅니다(개인 개발자 앱이라 MS 인증서가 없습니다).
7. **엔진 설치**: Strata 첫 실행 화면에 엔진 다운로드 버튼이 나옵니다. **Download를 누르지 말고** **"I already have the file"**을 누른 뒤 `E:\STRATA-BUNDLE\2-engine\strata-engine-0.1.81-windows-x86_64-cuda-cuda13.tar.gz`를 선택합니다.
8. **모델 등록**: Models 화면에서 **Qwen4-35B-A3B → Compact**를 고릅니다.
   - 저장 폴더는 **`C:\Users\<사용자이름>\Documents\Strata\Models`**(3번 폴더)로 지정하고 설치 버튼을 누릅니다.
   - 정상이라면 "already downloaded"로 인식하고, 파일 검사(SHA-256)와 1회 변환을 합니다. 수 분에서 20분 정도 걸립니다.
   - **다운로드 진행률이 올라가거나 네트워크 오류가 나면** 폴더가 어긋난 것입니다. 취소한 뒤 화면에 표시된 폴더 경로를 확인해 `qwen4-35b-a3b` 폴더를 그 아래로 옮기고 다시 시도하세요.
9. **실행 설정**:
   - Context: **64K**(65536). Claude Code를 쓰려면 32K로는 부족합니다.
   - MTP: **켜기**. Pictures(그림): 필요할 때만 켜기(이 PC에서는 CPU가 처리합니다).
   - 동시 요청: 1.
10. **Load 후 첫 대화**: "회의록 작성 요령을 5줄로 알려줘"를 입력해 한국어 답변과 속도를 확인합니다.
    - 화면을 찍어 보내 주시면 판단해 드립니다.
    - 첫 실행은 준비 작업 때문에 느릴 수 있습니다. 두 번째 질문부터의 속도로 판단하세요.
11. **코드 에이전트 확인**: 채팅 상단의 Mode를 **Manual**(기본값)로 둡니다. 파일을 바꾸기 전에 매번 Approve/Deny를 묻습니다.
    - 시험용 폴더를 하나 열고 "이 폴더의 파일 목록을 보여줘"로 시험합니다.
    - **Bypass**(묻지 않고 모두 실행)는 쓰지 마세요.

## 4. (선택) Claude Code를 Strata에 연결

1. Strata에서 모델을 Load한 상태로 브라우저 주소창에 `http://127.0.0.1:47831/v1/models`를 입력합니다.
   - 나오는 `"id"` 값이 모델 이름입니다. 화면이 안 뜨면 앱 설정에서 서버 주소(포트)를 확인하세요.
2. 바탕화면에 `claude-strata.bat` 파일을 만들고 아래 내용을 넣습니다. `<모델이름>`은 1번의 id로 바꿉니다.
   손으로 만들 필요 없이, 체크리스트 **C7**의 PowerShell 명령을 붙여 넣으면 모델 id까지 채워진 파일이 자동으로 생깁니다.
   ```bat
   @echo off
   set ANTHROPIC_BASE_URL=http://127.0.0.1:47831
   set ANTHROPIC_AUTH_TOKEN=local
   set ANTHROPIC_MODEL=<모델이름>
   set ANTHROPIC_SMALL_FAST_MODEL=<모델이름>
   set ANTHROPIC_DEFAULT_SONNET_MODEL=<모델이름>
   set ANTHROPIC_DEFAULT_OPUS_MODEL=<모델이름>
   set ANTHROPIC_DEFAULT_HAIKU_MODEL=<모델이름>
   set CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
   set DISABLE_AUTOUPDATER=1
   set DISABLE_TELEMETRY=1
   set CLAUDE_CODE_MAX_CONTEXT_TOKENS=65536
   set CLAUDE_CODE_MAX_OUTPUT_TOKENS=8192
   cd /d %USERPROFILE%\Documents
   claude
   ```
   - 주소 끝에 `/v1`을 붙이지 않습니다. Claude Code가 알아서 붙입니다.
   - 모든 모델 이름을 같게 해 두어야, 보조 작업 때 다른 모델을 부르지 않습니다.
3. 이 bat 파일을 더블클릭해 Claude Code를 실행합니다. `[claude-code:unrecognized_model]` 알림은 무시해도 됩니다.
4. 예전에 Claude Code를 Ollama에 연결하려고 **Windows 환경 변수**에 넣어 둔 `ANTHROPIC_…` 값이 있다면, 5단계에서 함께 지웁니다. bat 파일 안의 값이 우선 적용되므로 그 전에도 실행은 됩니다.

## 5. AnythingLLM을 Strata에 연결 (문서 검색용)

Strata 앱에서 모델을 Load한 상태여야 합니다. **Strata 앱을 닫으면 AnythingLLM도 답을 못 합니다.**

1. AnythingLLM → 설정(왼쪽 아래 렌치) → **AI 제공자 → LLM**을 엽니다.
2. LLM 제공자를 **Generic OpenAI**로 바꾸고 아래처럼 입력한 뒤 저장합니다.

   | 칸 | 값 |
   |---|---|
   | Base URL | `http://127.0.0.1:47831/v1` |
   | API Key | `local` (아무 글자나) |
   | Chat Model Name | 4장 1번에서 확인한 모델 id |
   | Token context window | `65536` |
   | Max Tokens | `4096` |

3. **임베더**는 그대로 둡니다. Ollama, `bge-m3:latest`인지 확인만 하세요. 바꾸면 문서를 전부 다시 색인해야 합니다.
4. **워크스페이스마다 다시 확인합니다.** 예전에 워크스페이스별로 Ollama 모델(9B, 35B 등)을 지정해 두었다면 그 설정이 남아 있습니다.
   - 각 워크스페이스의 톱니바퀴 → 채팅 설정 → 워크스페이스 LLM을 **시스템 기본값**으로 바꿉니다.
5. 문서가 있는 워크스페이스에서 그 문서 내용을 묻는 질문으로 시험합니다. 답 아래에 근거 문서(Citations)가 표시되면 성공입니다.
6. 답 앞에 생각 과정이 길게 보이면, Strata 앱 설정의 생각(Effort/Thinking) 옵션을 낮추세요. 사진을 보내 주시면 같이 보겠습니다.

## 6. 기존 것 정리: 로컬 AI가 자동으로

정리는 **스크립트가 정해진 것만 지우고, AI 에이전트는 그 스크립트를 실행하고 결과를 설명하며, 사람은 승인만** 하는 방식입니다.
- AI가 삭제 명령을 직접 만들게 하면 경로를 잘못 짚을 위험이 있습니다. 그래서 무엇을 지울지는 스크립트에 고정해 두었습니다.
- 지우는 것: Ollama 대화 모델 5개(qwen3.5-9b, qwen3.6-35b-a3b, exaone-3.5-7.8b, gemma-4-26b-a4b, qwen3-embedding-0.6b), `OLLAMA_CONTEXT_LENGTH`·`OLLAMA_FLASH_ATTENTION`·`OLLAMA_KV_CACHE_TYPE` 변수, Ollama를 가리키던 `ANTHROPIC_…` 변수, 예전 다운로드 폴더(`E:\LLM`, `C:\LLM` 등이 있으면).
- 절대 안 지우는 것: **bge-m3, AnythingLLM과 그 문서, Strata, USB 묶음**, 목록에 없는 Ollama 모델.
- 안전장치:
  - **Strata가 응답하지 않으면** 멈춥니다.
  - **AnythingLLM이 아직 Ollama로 대화하고 있으면**(5장을 안 했으면) 멈춥니다.
  - **bge-m3가 없으면** 멈춥니다.
  - 기본은 **점검만** 하고, `-Apply`를 붙여야 실제로 지웁니다. 모든 결과는 `cleanup-log-날짜.txt`에 남습니다.

**순서**
1. 5장까지 끝내고 며칠 써 봅니다. AnythingLLM에서 따로 보관할 대화가 있으면 미리 내보냅니다.
2. Strata 앱에서 모델을 Load하고, Ollama도 켜 둡니다(트레이 아이콘). 정리 스크립트가 bge-m3를 확인해야 하기 때문입니다.
3. 정리 스크립트를 `C:\Strata-tools`로 복사합니다. 로그도 이 폴더에 남습니다. PowerShell에 붙여 넣으세요.
   ```
   New-Item -ItemType Directory -Force C:\Strata-tools | Out-Null
   Copy-Item E:\STRATA-BUNDLE\cleanup-old-llm.ps1 C:\Strata-tools\ -Force
   Unblock-File C:\Strata-tools\cleanup-old-llm.ps1
   ```
4. Strata 앱에서 새 채팅을 열고 Mode가 **Manual**인지 확인한 뒤, 아래 지시문을 그대로 붙여 넣습니다.

   ```text
   C:\Strata-tools\cleanup-old-llm.ps1 파일을 먼저 읽고, 무엇을 지우고 무엇을 남기는지 한국어 표로 요약해.
   그다음 PowerShell 명령
   powershell -ExecutionPolicy Bypass -File "C:\Strata-tools\cleanup-old-llm.ps1"
   를 실행해서(점검만, 아무것도 안 지움) 결과를 [del], [keep], [STOP], [warn] 별로 정리해 보여줘.
   [STOP]이 있으면 원인과 해결 방법만 설명하고 멈춰.
   내가 "진행"이라고 답하면 같은 명령 끝에 -Apply 를 붙여 한 번만 실행하고, 끝나면 로그를 요약해.
   이 스크립트 말고 다른 삭제 명령(Remove-Item, del, rmdir, ollama rm 등)은 절대 직접 실행하지 마.
   ```
5. 에이전트가 명령을 실행하려 할 때마다 **Approve/Deny 카드**가 뜹니다. 명령 내용이 위 두 가지(점검, `-Apply`)인지 확인하고 Approve를 누릅니다.
6. 점검 결과 표에서 지울 목록을 확인하고 "진행"이라고 답합니다. 특히 예전 폴더의 경로와 용량을 꼭 확인하세요.
7. 끝나면 Ollama를 한 번 재시작합니다(트레이 아이콘 → Quit → 다시 실행). 그리고 AnythingLLM에서 문서 질문을 한 번 더 시험합니다.

> Claude Code(4장 bat)로도 같은 지시문을 쓸 수 있습니다. 명령마다 허용 여부를 묻는 기본 모드로 실행하세요.
>
> 에이전트가 이상하게 굴면 직접 PowerShell에서 같은 두 명령(점검 → `-Apply`)을 실행해도 결과는 같습니다.

## 7. 되돌리기 (Strata가 안 될 때)

6장(정리) 전이라면 Ollama 모델이 그대로 있으므로, AnythingLLM의 LLM 제공자를 다시 Ollama로 바꾸면 예전대로 돌아갑니다. 그래서 정리는 **반드시 맨 마지막**에 합니다.

| 증상 | 조치 |
|---|---|
| 엔진 설치나 실행 오류 | `4-extra\vc_redist.x64.exe` 설치 → 앱 재시작. 그래도 안 되면 엔진을 `backup-cuda12` 파일로 다시 설치 |
| 모델이 "drive" 모드(매우 느림)로 표시됨 | 다른 프로그램(브라우저, AnythingLLM, Ollama)을 닫아 RAM을 비우고 다시 Load. Context를 32K로 낮춤 |
| 다운로드를 시도함 | 3장 8번 참고(폴더 위치 확인) |

## 8. 알고 들어가야 할 위험

- **이 PC 조합(8 GB + RAM 32 GB)의 실측 기록은 Strata 문서에 없습니다.**
  - 그래픽카드에 다 못 올린 전문가는 RAM에 두고 CPU가 계산합니다(hybrid 모드).
  - 예상 생성 속도는 **초당 20~40토큰**(추정)입니다. 9B(31토큰/초)보다 느릴 수도 있지만, 대신 훨씬 똑똑하고 에이전트 작업에 강합니다.
- **RAM 32 GB는 빠듯합니다.** Strata를 쓸 때는 다른 큰 프로그램을 닫으세요.
- **오늘 배포된 버전(0.2.32)**이고 **개인 개발 프로젝트**입니다. 폐쇄망에서는 업데이트도 다시 반입해야 하니, 잘 돌면 굳이 업데이트하지 마세요.
- **오프라인 모델 등록(3장 8번)**은 Strata 코드를 읽고 확인한 동작입니다. 이 PC에서 직접 시험한 것은 아니므로 막히면 화면 사진을 보내 주세요.
- **그래픽카드 공유**: 문서를 올리거나 검색할 때 Ollama가 bge-m3(약 0.6~1 GB)를 그래픽카드에 잠깐 올립니다. 5분간 안 쓰면 자동으로 내려갑니다. Strata는 먼저 차지한 메모리를 유지하므로 보통 충돌하지 않지만, 대량 문서를 색인하는 동안에는 Strata 답변이 느려질 수 있습니다. **문서를 대량으로 올리는 작업은 Strata로 대화하지 않을 때** 하세요.
- **두 프로그램이 함께 떠 있어야 함**: AnythingLLM으로 문서를 질문하려면 Strata 앱(모델 Load)과 Ollama(트레이)가 모두 켜져 있어야 합니다.
- **AnythingLLM 설정 파일 위치**(`%APPDATA%\anythingllm-desktop\storage\.env`)는 정리 스크립트의 안전 점검에만 쓰입니다. 위치가 달라 못 찾으면 경고만 남기므로, 5장 설정은 눈으로 한 번 확인하세요.
- **라이선스**: Qwen4 모델의 이용 조건은 Hugging Face의 `Qwen/Qwen4-35B-A3B` 모델 카드를 따릅니다. 업무에 쓰기 전에 확인하세요. Strata 자체는 MIT 라이선스입니다.
