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
