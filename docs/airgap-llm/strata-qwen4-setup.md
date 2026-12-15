# Strata + Qwen4-35B-A3B 전면 개편 안내서 (폐쇄망 PC)

> 대상: HP Elite Tower 800 G9 · i7-13700 · RAM 32 GB · RTX 4060 8 GB · 드라이버 596.71 (`MY-PC.md`)
> 기준: Strata **0.2.32** (2026-12-15 배포), 엔진 0.1.81, Qwen4-35B-A3B **Compact v3**
> 모든 파일 크기·SHA-256은 2026-12-15에 GitHub 릴리스와 Strata 코드의 고정값으로 확인했습니다.

## 1. 최종 구성 (한 프로그램 + 모델 하나)

| 역할 | 이전 | 개편 후 |
|---|---|---|
| LLM 엔진 | Ollama | **Strata 엔진 (CUDA 13)** |
| 모델 | 대화용 4개 + 임베딩용 2개 (약 48 GB) | **Qwen4-35B-A3B Compact 하나** (약 28 GB) |
| 대화 창 | AnythingLLM | **Strata 데스크톱 앱의 채팅 창** |
| 코드 에이전트 | Claude Code → Ollama | **Strata 앱 내장 에이전트** (파일 읽기·수정·명령 실행, 매번 승인) + 필요할 때 **Claude Code → Strata** |

Strata 앱 하나가 엔진, 대화 창, 코드 에이전트를 모두 맡습니다. Ollama, AnythingLLM, 기존 모델은 새 구성을 확인한 뒤 지웁니다(5단계).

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

**받는 방법:**
1. USB(또는 외장 디스크)를 **exFAT 또는 NTFS**로 포맷합니다. FAT32는 4 GB 넘는 파일을 담지 못합니다. 여유 공간은 32 GB 이상이 필요합니다.
2. 인터넷 PC에서 아래 주소의 스크립트를 받아 USB에 저장합니다.
   `https://raw.githubusercontent.com/pyhgoshift/ai-auto-review/claude/air-gapped-llm-deployment-sjrycv/scripts/airgap/download-strata-bundle.ps1`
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
   - 최종 경로: `C:\Users\<사용자이름>\Documents\Strata\Models`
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

1. Strata에서 모델을 Load한 상태로 브라우저 주소창에 `http://127.0.0.1:8080/v1/models`를 입력합니다.
   - 나오는 `"id"` 값이 모델 이름입니다. 화면이 안 뜨면 앱 설정에서 서버 주소(포트)를 확인하세요.
2. 바탕화면에 `claude-strata.bat` 파일을 만들고 아래 내용을 붙여 넣습니다. `<모델이름>`은 1번의 id로 바꿉니다.
   ```bat
   @echo off
   set ANTHROPIC_BASE_URL=http://127.0.0.1:8080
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

## 5. 기존 것 정리 (새 구성을 며칠 써 보고 문제가 없을 때)

지우기 전에 **AnythingLLM에서 남겨야 할 대화와 문서**를 따로 저장해 두세요.

1. **Ollama 삭제**: 설정 → 앱 → 설치된 앱 → Ollama → 제거합니다.
   - 이어서 `C:\Users\<사용자이름>\.ollama` 폴더를 삭제합니다. 모델 약 48 GB가 여기 있습니다.
2. **AnythingLLM 삭제**: 설정 → 앱 → AnythingLLM → 제거합니다.
   - 이어서 `C:\Users\<사용자이름>\AppData\Roaming\anythingllm-desktop` 폴더를 삭제합니다.
3. **환경 변수 정리**: "시스템 환경 변수 편집" → 환경 변수 → 사용자 변수에서 아래 항목을 삭제합니다.
   - `OLLAMA_CONTEXT_LENGTH`, `OLLAMA_FLASH_ATTENTION`, `OLLAMA_KV_CACHE_TYPE`
   - Ollama를 가리키는 `ANTHROPIC_…` 항목
4. **예전 다운로드 정리**: `E:\LLM` 등 예전 llama.cpp, GGUF 폴더는 내용을 확인한 뒤 삭제합니다.
5. **USB 묶음은 보관**합니다. 재설치나 고장에 대비한 유일한 원본입니다.

## 6. 되돌리기 (Strata가 안 될 때)

5단계 전이라면 Ollama와 AnythingLLM이 그대로 있으므로, Strata 앱을 닫고 Ollama를 다시 켜면 예전대로 돌아갑니다. 그래서 정리는 **반드시 맨 마지막**에 합니다.

| 증상 | 조치 |
|---|---|
| 엔진 설치나 실행 오류 | `4-extra\vc_redist.x64.exe` 설치 → 앱 재시작. 그래도 안 되면 엔진을 `backup-cuda12` 파일로 다시 설치 |
| 모델이 "drive" 모드(매우 느림)로 표시됨 | 다른 프로그램(브라우저, AnythingLLM, Ollama)을 닫아 RAM을 비우고 다시 Load. Context를 32K로 낮춤 |
| 다운로드를 시도함 | 3장 8번 참고(폴더 위치 확인) |

## 7. 알고 들어가야 할 위험

- **이 PC 조합(8 GB + RAM 32 GB)의 실측 기록은 Strata 문서에 없습니다.**
  - 그래픽카드에 다 못 올린 전문가는 RAM에 두고 CPU가 계산합니다(hybrid 모드).
  - 예상 생성 속도는 **초당 20~40토큰**(추정)입니다. 9B(31토큰/초)보다 느릴 수도 있지만, 대신 훨씬 똑똑하고 에이전트 작업에 강합니다.
- **RAM 32 GB는 빠듯합니다.** Strata를 쓸 때는 다른 큰 프로그램을 닫으세요.
- **오늘 배포된 버전(0.2.32)**이고 **개인 개발 프로젝트**입니다. 폐쇄망에서는 업데이트도 다시 반입해야 하니, 잘 돌면 굳이 업데이트하지 마세요.
- **오프라인 모델 등록(3장 8번)**은 Strata 코드를 읽고 확인한 동작입니다. 이 PC에서 직접 시험한 것은 아니므로 막히면 화면 사진을 보내 주세요.
- **문서 검색**: AnythingLLM처럼 문서 수백 개를 미리 색인해 두고 찾는 기능은 Strata에 없습니다. 그런 작업이 핵심 업무라면 AnythingLLM만 남기고 Strata에 연결하는 방법이 있습니다(Generic OpenAI, `http://127.0.0.1:8080/v1`). 다만 이 경우 임베딩용으로 Ollama + bge-m3(0.6 GB)를 함께 남겨야 합니다.
- **라이선스**: Qwen4 모델의 이용 조건은 Hugging Face의 `Qwen/Qwen4-35B-A3B` 모델 카드를 따릅니다. 업무에 쓰기 전에 확인하세요. Strata 자체는 MIT 라이선스입니다.
