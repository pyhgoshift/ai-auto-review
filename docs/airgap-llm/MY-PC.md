# 로컬 폐쇄망 PC 사양 (기준 장비)

> 2026-12-15 사용자 제공. 로컬 LLM 관련 답변·스크립트는 이 사양을 기준으로 합니다.
> 장치 ID와 제품 ID는 공개 저장소에 올리지 않기 위해 의도적으로 기록하지 않았습니다.

| 항목 | 값 |
|---|---|
| 모델 | HP Elite Tower 800 G9 Desktop PC |
| OS | Windows 11, 64비트 (x64) |
| CPU | Intel Core i7-13700 (13세대, 16코어 / 24스레드, 기본 2.10 GHz) |
| RAM | 32 GB (사용 가능 31.7 GB, 4000 MT/s) |
| GPU | NVIDIA GeForce RTX 4060, **VRAM 8 GB** (7,956 MB) (+ Intel UHD 770 내장) |
| NVIDIA 드라이버 | **596.71** (Windows 표기 32.0.15.9671, 2026-06-09, WHQL, WDDM 3.2) — 2026-12-15 DirectX 진단 도구로 확인 |
| 저장소 | 466 GB 중 220 GB 사용 (약 246 GB 여유) |
| 네트워크 | 완전 폐쇄망 — 파일은 USB 반입으로만 가능, 반입 절차가 까다로움 |
| 사용 중인 LLM 프로그램 | **AnythingLLM Desktop** (2026-12-15 사용자 확인). 이 저장소의 `setup-llm.ps1`·20단계 가이드대로는 설치하지 않음 |
| AnythingLLM 설정 (2026-12-15 화면) | Provider **Ollama** (`http://127.0.0.1:11434`), 모델 **`gemma-4-26b-a4b:latest`** (Gemma 4 26B-A4B MoE, Q4 약 16 GB), context 32768, Keep Alive **No cache** |
| 터미널 AI 도구 (2026-12-15 사용자 확인) | **Claude Code를 폐쇄망 PC에 설치해 Ollama의 Qwen 모델에 연결해 사용 중** — 매우 느림. Claude Code는 요청마다 2만 토큰 안팎의 지시문·도구 설명을 보내므로 context 8192로는 부족(잘림) |
| Ollama에 설치된 모델 (2026-12-15 화면) | 대화용: `qwen3.5-9b` 6.6 GB, `qwen3.6-35b-a3b` 22 GB, `exaone-3.5-7.8b` 4.8 GB, `gemma-4-26b-a4b` 14 GB / 임베딩용: `bge-m3` 634 MB, `qwen3-embedding-0.6b` 639 MB (`ollama list`로 확인) |

## 이 사양에서 나오는 판단
- **VRAM 8 GB**: 9B급(약 5.7 GB)은 그래픽카드에 통째로 들어가 빠릅니다. 그보다 큰 모델은 일부를 RAM에 두는 방식(MoE 오프로드)이 필요합니다.
- **RAM 32 GB**: 35B-A3B급 MoE(Qwen3.6-35B-A3B 22 GB, Strata Qwen4-35B-A3B Compact 15.3 GB + PLE 11.5 GB)는 실행할 수 있습니다. 다만 여유가 크지 않아 다른 큰 프로그램과 동시에 쓰면 느려질 수 있습니다. `setup-llm.ps1`은 RAM 31 GB 이상이면 35B 모델을 자동으로 받습니다(이 PC는 해당).
- **디스크 여유 약 246 GB**: 모델 여러 개(수십 GB)를 함께 보관해도 충분합니다.
- **드라이버 596.71**: llama.cpp CUDA 12.4 빌드(551 이상 필요), Strata cuda13 엔진(580 이상)·cuda12 엔진(575.51 이상) 모두 사용 가능합니다. **드라이버는 반입할 필요가 없습니다.** Strata는 cuda13 엔진을 우선 사용하고, cuda12는 예비로 둡니다.

## 실측 기록
| 날짜 | 모델 | 조건 | 불러오기(load) | 생성 속도(eval rate) | 비고 |
|---|---|---|---|---|---|
| 2026-12-15 | `qwen3.5-9b` (6.6 GB) | `ollama run --verbose`, 생각 모드 켜짐, 영어 질문 | 17.5초 | **31.3 토큰/초** (826토큰, 26.4초) | 총 44.2초 중 불러오기 17.5초, 출력의 상당 부분이 생각 과정 |
| 2026-12-15 | `qwen3.5-9b` (6.6 GB) | `--think=false`, 한국어 질문, 모델 이미 메모리에 있음 | 0.01초 | **31.5 토큰/초** (111토큰, 3.5초) | **총 4.0초**. 생각 모드 끄기 + 모델 유지로 44초 → 4초. 한국어 답변 품질 양호 |
| 2026-12-15 | `qwen3.5-9b` | `ollama ps` (위 측정 직후) | – | – | 메모리 6.7 GB, **CPU 16% / GPU 84%**, context 16384, 유지 약 30분. 그래픽카드에 다 들어가지 못함 → context 8192·KV q8_0로 100% GPU 목표 |

## 목표 구성 (2026-12-15 결정)
- **Strata 0.2.32 데스크톱 앱 하나**(엔진 + 채팅 창 + 내장 코드 에이전트) + **Qwen4-35B-A3B Compact v3** 모델 하나. 필요할 때 Claude Code를 Strata의 Anthropic 접속 창구(`http://127.0.0.1:47831`)에 연결.
- **절충안 채택**: AnythingLLM은 문서 검색(RAG)용으로 유지하고 LLM만 Strata(Generic OpenAI, `http://127.0.0.1:47831/v1`)로 교체. Ollama는 임베딩용 `bge-m3` 하나만 유지.
- 나머지 Ollama 모델·변수·예전 폴더는 Strata가 안정적으로 돌아가는 것을 확인한 뒤 `scripts/airgap/cleanup-old-llm.ps1`로 정리(로컬 AI 에이전트가 실행, 사람이 승인, 기본은 점검만).
- 반입 묶음: `scripts/airgap/download-strata-bundle.ps1`(약 29.6 GB). 설치 절차: `docs/airgap-llm/strata-qwen4-setup.md`.
- LM Studio는 도입하지 않음(엔진이 둘이 되고, Strata 팩을 못 쓰며, 폐쇄망에서 런타임 갱신이 어려움).

## Strata 설치 결과 (2026-12-16)
- 폐쇄망 USB 드라이브 문자는 **D:** (인터넷 PC에서는 F:). PowerShell은 **(x86) 아닌** "Windows PowerShell"을 써야 `nvidia-smi`가 보임.
- 사전 점검: WebView2 158.0, VC++ v14.44, CUDA 13.2(드라이버 596.71), C: 여유 133 GB, 문서 폴더 `C:\Users\user\Documents`(OneDrive 아님), 스크립트 실행 가능.
- 설치 위치: 모델 `Documents\Strata\Models\qwen4-35b-a3b`, 앱 `%LOCALAPPDATA%\Programs\Strata`, 엔진 `%LOCALAPPDATA%\Strata`.
- **주의**: Qwen4-35B-A3B는 기본 엔진 외에 전용 엔진 `strata-q4-lite`가 따로 필요(첫 반입에서 빠져 2차 반입). 설치는 `5-q4-lite\install-q4-lite-engine.bat`.
- 첫 채팅 실측: Compact, 컨텍스트 64K, 사진 인식 끔 → **33.8 tok/s**, 프롬프트 처리 1396 tok/s, 186토큰 답 13.5 s(생각 1 s). 이전 Ollama qwen3.5-9b(31 tok/s)보다 빠르면서 35B급 품질.
- 관찰: 답에 한자/일본어(事実)가 섞이는 경우가 가끔 있음.
- **접속 주소**: Strata 데스크톱 앱의 외부용 API는 **`http://127.0.0.1:47831/v1`**(앱 고정 포트, 화면의 "API 서비스"에 표시). 8080은 앱이 쓰지 않음(엔진 내부 포트는 18500번대 자동).
- AnythingLLM(Generic OpenAI → Strata 47831) + bge-m3 문서 검색 동작 확인(2026-12-16). 인원 질문에 주간보고서와 투입인력대장을 대조해 불일치까지 지적, 단 **생각 1분 23초**.
  원인: AnythingLLM Generic OpenAI는 `reasoning_effort`를 보내지 않고, Strata(Qwen4)는 값이 없으면 `high`로 생각함(serve/qwen4_dialect.py). 앱 쪽에 API 기본값 설정 없음.
  선택지: (1) 그대로 사용(분석 품질 우선) (2) 빠른 질문은 Strata 채팅에서 생각 수준 낮춤 (3) 다음 반입 때 `reasoning_effort`를 넣어 주는 작은 로컬 중계 스크립트 추가.
- Claude Code v2.1.145 → Strata 연결 확인(2026-12-16): 바탕화면 `claude-strata.bat`(ANTHROPIC_BASE_URL=http://127.0.0.1:47831), 화면 모델 `qwen4-35b-a3b-compact`, 첫 질문 25초.
- 매일 켜는 순서: Strata 실행 → 모델 화면에서 Qwen4-35B-A3B **불러오기** → Ollama → AnythingLLM / claude-strata.bat.
- **정리 완료(2026-12-16)**: Ollama 모델 5개 삭제(qwen3.5-9b, qwen3.6-35b-a3b, exaone-3.5-7.8b, qwen3-embedding-0.6b, gemma-4-26b-a4b) → `ollama list` = **bge-m3만**. 비상용 Ollama 대화 모델 없음 → 복구는 USB `STRATA-BUNDLE`로 Strata 재설치.
  위의 "Ollama 설치 모델" 목록과 qwen3.5-9b 측정치는 이제 과거 기록.
