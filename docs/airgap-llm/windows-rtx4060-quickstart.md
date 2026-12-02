# 폐쇄망 Windows 11 + RTX 4060 — 한국어 로컬 LLM 20단계 설치 가이드

> 대상 PC: Windows 11, Intel i7 13세대, NVIDIA RTX 4060(VRAM 8GB로 가정), 인터넷 없음
> 구성: **llama.cpp(설치 프로그램 없이 압축만 풀면 되는 실행 파일) + Qwen 3.5 9B 모델 + 내장 웹 채팅 화면**
> 작성 기준일: 2026-12-02. 아래 다운로드 주소와 SHA256 값은 작성일에 실제로 존재하는지 확인했습니다.

---

## 왜 이 구성인가 (한 번만 읽고 넘어가세요)

| 선택 | 이유 | 포기한 것 |
|---|---|---|
| **llama.cpp 압축판** | 설치 과정 없이 압축만 풀면 끝납니다. 자동 업데이트나 외부 접속 시도가 없습니다. 웹 채팅 화면이 내장돼 있습니다. 문제가 생기면 폴더만 지우면 원상복구됩니다 | LM Studio 같은 예쁜 프로그램 화면 (LM Studio는 첫 실행 때 엔진을 인터넷에서 받으려 할 수 있어서 폐쇄망에는 불리합니다) |
| **Qwen 3.5 9B (Q4_K_M, 5.7GB)** | 8GB 그래픽카드 메모리(VRAM)에 통째로 들어가 빠릅니다. 한국어가 자연스럽고, Apache 2.0 라이선스라 업무에 써도 됩니다 | 27B 이상 대형 모델의 품질 |
| (선택) **Qwen 3.6 35B-A3B (22GB)** | RAM이 32GB 이상이면 사용할 수 있는 상위 모델입니다. 실제 계산에는 매번 약 3B 분량만 쓰는 구조(MoE)라서, 일부를 CPU 메모리에 두어도 쓸 만한 속도가 나옵니다 | RAM 32GB 이상 필요, 9B보다 느림 |

> 참고: 한국어 특화 모델인 EXAONE(LG)은 한국어가 매우 좋지만 **비상업 라이선스**라서 업무용으로 쓰려면 법무 확인이 필요합니다(라이선스 원문 확인 필요). 그래서 기본 추천에서 뺐습니다.

---

## A. 사전 확인 — 폐쇄망 PC에서 (5분)

### 1단계. 폐쇄망 PC 사양 확인하기
폐쇄망 PC에서 **명령 프롬프트**(시작 → `cmd` 입력)를 열고 아래를 입력합니다.
```bat
nvidia-smi
```
화면에서 다음 3가지를 종이에 적습니다.

| 확인 항목 | 화면 위치 | 판단 |
|---|---|---|
| GPU 메모리 | 가운데 `xxxxMiB / 8188MiB` 의 뒤쪽 숫자 | 8188(=8GB)이면 이 가이드 그대로. 16GB(4060 Ti 16GB)면 19단계에서 상위 모델 권장 |
| CUDA Version | 오른쪽 위 `CUDA Version: 12.x` | **12.4 이상이면 드라이버 반입 불필요.** 미만이거나 `nvidia-smi`가 없다고 나오면 4단계에서 드라이버 반입 |
| Driver Version | 왼쪽 위 | 기록만 해 둠 |

이어서 **작업 관리자**(Ctrl+Shift+Esc) → 성능 → 메모리에서 **RAM 용량**도 적습니다. 32GB 이상이면 6단계의 상위 모델도 반입할 수 있습니다.

---

## B. 반입 준비 — 인터넷 PC에서 (30~60분, 다운로드 속도에 따라)

### 2단계. 반입 폴더 만들기
인터넷 PC의 D: 드라이브(또는 아무 곳)에 아래처럼 폴더를 만듭니다.
```
D:\LLM\
 ├─ app\       ← 프로그램
 ├─ models\    ← 모델 파일
 └─ setup\     ← 드라이버·보조 설치 파일
```

### 3단계. llama.cpp 프로그램 다운로드 (2개 파일, 모두 `app\`에 저장)
브라우저 주소창에 그대로 붙여 넣으면 다운로드됩니다.
```
https://github.com/ggml-org/llama.cpp/releases/download/b9014/llama-b9014-bin-win-cuda-12.4-x64.zip
https://github.com/ggml-org/llama.cpp/releases/download/b9014/cudart-llama-bin-win-cuda-12.4-x64.zip
```
- 첫 번째는 프로그램 본체(약 214MB), 두 번째는 **CUDA 실행 라이브러리**입니다. **두 번째 파일을 빠뜨리면 그래픽카드를 쓰지 못하고 CPU로만 느리게 돕니다.** 가장 흔한 실수입니다.
- 왜 b9014인가: Qwen 3.5 계열 같은 하이브리드 구조 모델의 대화 캐시 처리가 개선된 빌드로, 실제 운영 사례(ODS 프로젝트)에서 검증되었습니다.

### 4단계. 보조 설치 파일 다운로드 (`setup\`에 저장)
- **Visual C++ 재배포 패키지(필수로 챙기기)**: `https://aka.ms/vs/17/release/vc_redist.x64.exe`
  이미 깔려 있는 PC가 많지만, 없으면 `VCRUNTIME140.dll을 찾을 수 없습니다` 오류가 납니다. 파일이 작으니 무조건 챙깁니다.
- **NVIDIA 드라이버(1단계에서 CUDA Version이 12.4 미만인 경우만)**: nvidia.com → 드라이버 다운로드 → GeForce RTX 40 Series / RTX 4060 / Windows 11 → **Studio 드라이버** 권장(업무용으로 더 안정적). 노트북이면 "Notebooks" 항목을 선택합니다.

### 5단계. 모델 다운로드 (`models\`에 저장) — 필수
```
https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/resolve/3885219b6810b007914f3a7950a8d1b469d598a5/Qwen3.5-9B-Q4_K_M.gguf
```
- 파일 크기: **5,680,522,464 바이트(약 5.7GB)**
- 정상 파일의 SHA256: `03b74727a860a56338e042c4420bb3f04b2fec5734175f4cb9fa853daf52b7e8`

### 6단계. (선택) 상위 모델 다운로드 — RAM 32GB 이상일 때만
```
https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF/resolve/a483e9e6cbd595906af30beda3187c2663a1118c/Qwen3.6-35B-A3B-UD-Q4_K_M.gguf
```
- 파일 크기: 22,134,528,992 바이트(약 22GB)
- SHA256: `ac0e2c1189e055faa36eff361580e79c5bd6f8e76bffb4ce547f167d53e31a61`
- 9B 모델이 기본입니다. 이 모델은 9B가 정상 동작한 다음에 시도합니다.

### 7단계. 실행 파일(배치 파일) 2개 만들기 (`D:\LLM\`에 저장)
메모장을 열고 아래 내용을 붙여 넣은 뒤 **파일 형식: 모든 파일**, 이름 `1-시작-9B.bat`으로 저장합니다.
```bat
@echo off
chcp 65001 >nul
cd /d C:\LLM\app
echo 로컬 AI를 시작합니다. 이 창을 닫으면 AI가 종료됩니다.
echo 준비가 끝나면 브라우저에서 http://127.0.0.1:8080 을 여세요.
llama-server.exe -m C:\LLM\models\Qwen3.5-9B-Q4_K_M.gguf -ngl 99 -c 16384 --reasoning off --host 127.0.0.1 --port 8080
pause
```
옵션 설명:
| 옵션 | 뜻 | 바꿀 때 |
|---|---|---|
| `-ngl 99` | 모델 전체를 그래픽카드에 올림 | 메모리 부족 오류가 나면 19단계 참고 |
| `-c 16384` | 한 번에 기억하는 대화 길이(약 1만~1.5만 한글 글자) | 긴 문서를 다룰 때 `32768`로 |
| `--reasoning off` | "생각하는 과정" 출력을 끔 → 답이 빠름 | 복잡한 추론이 필요하면 이 옵션을 지움 |
| `--host 127.0.0.1` | **이 PC에서만** 접속 가능(보안) | 다른 PC에서 접속하게 하려면 보안 승인 후 변경 |

(6단계 모델도 받았다면) 같은 방식으로 `2-시작-35B.bat`을 만듭니다.
```bat
@echo off
chcp 65001 >nul
cd /d C:\LLM\app
llama-server.exe -m C:\LLM\models\Qwen3.6-35B-A3B-UD-Q4_K_M.gguf -ngl 99 --n-cpu-moe 40 -c 16384 --reasoning off --host 127.0.0.1 --port 8080
pause
```
`--n-cpu-moe 40`은 모델의 "전문가(expert)" 부분을 CPU 메모리(RAM)에 두라는 뜻입니다. 8GB 그래픽카드에서 이 큰 모델을 돌리는 핵심 옵션입니다.

### 8단계. 해시 목록 만들기 (반입 서류 겸 무결성 검증용)
`D:\LLM`에서 PowerShell을 엽니다(폴더 빈 곳에서 Shift+우클릭 → "PowerShell 창 열기"). 아래를 실행합니다.
```powershell
Get-ChildItem -Recurse -File | Where-Object Name -ne 'SHA256SUMS.txt' |
  ForEach-Object { "{0}  {1}" -f (Get-FileHash $_.FullName -Algorithm SHA256).Hash, $_.FullName.Substring((Get-Location).Path.Length+1) } |
  Set-Content SHA256SUMS.txt -Encoding UTF8
Get-Content SHA256SUMS.txt
```
모델 파일 줄의 해시가 5단계(그리고 6단계)의 값과 같은지 눈으로 확인합니다. 대소문자는 상관없습니다. **다르면 다운로드가 깨진 것이니 다시 받습니다.**

### 9단계. USB에 복사하기 — 파일 형식 주의
- USB가 **FAT32이면 4GB 넘는 파일(모델)을 복사할 수 없습니다.** 탐색기에서 USB 우클릭 → 속성 → "파일 시스템"을 확인합니다.
- FAT32이면 USB를 **exFAT**로 포맷한 뒤 복사합니다(포맷하면 USB 안의 내용이 지워집니다). 보안 USB라 포맷을 할 수 없으면 반입 담당자에게 "4GB 넘는 파일이 있다"고 미리 알립니다.
- `D:\LLM` 폴더를 통째로 USB에 복사합니다.

### 10단계. 반입 신청하기
반입 서류에 `SHA256SUMS.txt`를 첨부하고 아래 내용을 적습니다.

| 품목 | 출처 | 라이선스 |
|---|---|---|
| llama.cpp b9014 (CUDA 12.4 빌드) | github.com/ggml-org/llama.cpp | MIT |
| Qwen3.5-9B-Q4_K_M.gguf | huggingface.co/unsloth/Qwen3.5-9B-GGUF | Apache 2.0 |
| (선택) Qwen3.6-35B-A3B | huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF | Apache 2.0 |
| VC++ 재배포 패키지 / NVIDIA 드라이버 | Microsoft / NVIDIA 공식 | 제조사 약관 |

> 보안 담당자가 물어볼 수 있는 내용: "모델 파일(.gguf)은 숫자 데이터 파일이며, 실행 프로그램은 llama.cpp 하나입니다. 이 PC에서만 접속되도록(127.0.0.1) 설정했고, 외부로 통신하는 기능은 쓰지 않습니다."

---

## C. 설치 — 폐쇄망 PC에서 (20분)

### 11단계. 폴더 복사하기
USB의 `LLM` 폴더를 **`C:\LLM`** 위치로 복사합니다(배치 파일이 이 경로를 기준으로 작성되어 있습니다). 결과적으로 `C:\LLM\app`, `C:\LLM\models`, `C:\LLM\setup`이 생겨야 합니다.

### 12단계. 파일이 온전한지 확인하기
`C:\LLM`에서 PowerShell을 열고 실행합니다.
```powershell
$bad = 0
Get-Content .\SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  if ((Get-FileHash $path -Algorithm SHA256).Hash -ne $hash) { Write-Host "불일치: $path" -ForegroundColor Red; $bad++ }
}
if ($bad -eq 0) { Write-Host "모두 정상" -ForegroundColor Green }
```
"모두 정상"이 나오면 다음 단계로 갑니다. 불일치가 나오면 그 파일만 USB에서 다시 복사합니다.

### 13단계. 보조 프로그램 설치하기
1. `C:\LLM\setup\vc_redist.x64.exe`를 실행합니다. "이미 설치됨"이 나오면 닫으면 됩니다.
2. (드라이버를 반입한 경우만) 드라이버를 설치합니다 → "사용자 정의 설치" → "그래픽 드라이버"만 선택 → 재부팅합니다. 재부팅 후 `nvidia-smi`로 CUDA Version이 12.4 이상인지 확인합니다.

### 14단계. llama.cpp 압축 풀기 + 차단 해제
`C:\LLM`에서 PowerShell로 실행합니다(두 zip을 **같은 폴더**에 풉니다).
```powershell
Expand-Archive .\app\llama-b9014-bin-win-cuda-12.4-x64.zip -DestinationPath .\app -Force
Expand-Archive .\app\cudart-llama-bin-win-cuda-12.4-x64.zip -DestinationPath .\app -Force
Get-ChildItem .\app -Recurse | Unblock-File
Test-Path .\app\llama-server.exe
```
- 마지막 줄이 `True`면 성공입니다. `False`면 zip 안에 하위 폴더가 있는 경우이니 `llama-server.exe`가 있는 폴더의 파일들을 `C:\LLM\app`으로 옮깁니다.
- `Unblock-File`은 "인터넷에서 받은 파일" 표시를 지워서 실행 경고 창을 줄여 줍니다.
- 그리고 `C:\LLM`에 있는 `.bat` 파일 2개는 바탕화면에 복사해 둡니다.

### 15단계. 그래픽카드 인식 확인하기 (가장 중요한 점검)
```powershell
C:\LLM\app\llama-server.exe --list-devices
```
- 정상: `CUDA0: NVIDIA GeForce RTX 4060 (8187 MiB, ...)` 같은 줄이 보입니다.
- **아무 장치도 안 보이면** 그래픽카드를 못 쓰는 상태입니다. 16단계로 가지 말고 아래 "문제 해결표"의 1번을 보세요.

---

## D. 실행과 사용

### 16단계. AI 시작하기
바탕화면의 `1-시작-9B.bat`을 더블클릭합니다. 검은 창에 글자가 흐르다가 아래 문구가 보이면 준비가 끝난 것입니다(보통 10~30초).
```
main: server is listening on http://127.0.0.1:8080
```
- Windows 방화벽 창이 뜨면 "취소"를 눌러도 됩니다(이 PC 안에서만 쓰므로 영향 없음).
- **검은 창을 닫으면 AI도 꺼집니다.** 쓰는 동안 최소화만 해 두세요.

### 17단계. 브라우저에서 대화하기 + 한국어 설정
1. Edge 또는 Chrome에서 `http://127.0.0.1:8080`을 엽니다. 채팅 화면이 나옵니다.
2. 화면의 **설정(톱니바퀴) → System Message**에 아래를 넣고 저장합니다. 모델이 가끔 영어나 한자를 섞어 답하는 것을 줄여 줍니다.
   ```
   당신은 업무를 돕는 한국어 비서입니다. 항상 자연스러운 한국어로 답하고, 영어·한자를 섞지 마십시오. 모르는 내용은 추측하지 말고 모른다고 답하십시오.
   ```
3. 한국어 확인 질문 3개를 해 봅니다.
   - `다음 문장을 공문서 어투로 바꿔줘: 내일 회의 3시로 미뤄졌어요.`
   - `보고서 작성 시 두괄식 구성의 장점을 3가지로 요약해줘.`
   - `아래 내용을 표로 정리해줘: 사과 3개 1500원, 배 2개 4000원, 귤 10개 3000원`

### 18단계. 그래픽카드로 돌고 있는지 확인하기
- 답변이 나오는 동안 **작업 관리자 → 성능 → GPU**의 "전용 GPU 메모리"가 약 6~7GB 사용 중이어야 합니다.
- 검은 창에 답변마다 `... tokens per second` 수치가 나옵니다. RTX 4060 + 9B 모델이면 **대략 초당 30~50 토큰**(한글 1~2글자 ≈ 1토큰)이 정상입니다 [추정치]. **초당 5 이하면 CPU로 돌고 있는 것**이니 15단계로 돌아갑니다.

### 19단계. 내 업무에 맞게 조정하기
| 상황 | 조치(`.bat` 파일을 메모장으로 열어 수정) |
|---|---|
| 긴 문서(수십 쪽)를 붙여 넣고 싶다 | `-c 16384` → `-c 32768`. 메모리 부족 오류가 나면 다시 16384로 |
| 실행할 때 `out of memory` / `failed to allocate` 오류 | `-c` 값을 절반으로 줄임 → 그래도 나면 `-ngl 99` → `-ngl 28` |
| 답이 더 깊이 생각했으면 좋겠다 | `--reasoning off` 부분을 지움(답이 느려지고 길어짐) |
| (RAM 32GB 이상) 품질을 더 높이고 싶다 | `2-시작-35B.bat`을 실행. GPU 메모리에 여유가 있으면 `--n-cpu-moe 40`을 35 → 30 순으로 줄여 속도를 올림(줄이다가 메모리 오류가 나면 직전 값으로 되돌림) |
| 9B와 35B를 비교하고 싶다 | 17단계의 질문 3개를 똑같이 해 보고, 결과가 더 마음에 드는 쪽을 씀(두 개를 동시에 켜지는 마세요) |

### 20단계. 백업과 되돌리기 준비 (꼭 하세요)
1. **USB 원본은 지우지 말고 보관합니다.** 폐쇄망에서는 이것이 유일한 재설치 수단입니다.
2. 정상 동작이 확인된 `.bat` 파일은 `C:\LLM\백업\` 폴더에 날짜를 붙여 복사해 둡니다(예: `1-시작-9B_20261202.bat`).
3. 나중에 새 버전의 llama.cpp를 반입하면 **기존 `app` 폴더를 지우지 말고** `app-새버전` 폴더에 풀어서 시험합니다. 문제가 있으면 `.bat`의 `cd /d` 경로만 원래대로 되돌립니다.
4. 완전히 지우고 싶으면 `C:\LLM` 폴더를 삭제하면 끝입니다. 레지스트리나 서비스에 남는 것이 없습니다.

---

## 문제 해결표

| 증상 | 원인 | 해결 |
|---|---|---|
| 1. `--list-devices`에 장치가 안 보임 / 매우 느림 | cudart 파일 누락, 또는 드라이버가 낮음 | `C:\LLM\app`에 `cudart64_12.dll`, `cublas64_12.dll`이 있는지 확인 → 없으면 14단계 다시 → `nvidia-smi`의 CUDA Version이 12.4 미만이면 드라이버 반입(4단계) |
| 2. `VCRUNTIME140.dll을 찾을 수 없습니다` | VC++ 미설치 | 13단계 1번 |
| 3. 창이 바로 닫힘 | 경로 오타 또는 모델 파일 없음 | `.bat`의 맨 끝 `pause` 덕분에 오류 메시지가 보입니다. `C:\LLM\models\` 파일명이 `.bat` 안의 이름과 정확히 같은지 확인 |
| 4. `error: invalid argument: --reasoning` | 다른 버전의 llama.cpp 사용 중 | `.bat`에서 `--reasoning off`를 지움 |
| 5. `address already in use` | 이미 실행 중 | 다른 검은 창을 닫거나 `--port 8081`로 바꿔 실행 후 `http://127.0.0.1:8081` 접속 |
| 6. 브라우저에서 접속 안 됨 | 아직 로딩 중 | 검은 창에 `server is listening`이 뜰 때까지 기다림 |
| 7. 답에 영어·한자가 섞임 | 모델 특성 | 17단계 System Message 확인. 질문 끝에 "한국어로 답해줘"를 붙임 |
| 8. 해시 불일치 | 복사 중 손상 / FAT32 잘림 | 9단계 USB 형식 확인 후 해당 파일만 다시 복사 |

---

## 이 가이드의 가정과 한계 (반드시 확인)
- **RTX 4060의 VRAM을 8GB로 가정했습니다.** 4060 Ti 16GB라면 9B는 `-c 65536`까지 가능하고, Qwen 3.5 27B(16.7GB)는 VRAM과 RAM을 나눠 쓰는 방식(일부 오프로드)으로도 검토할 수 있습니다.
- "i7 1300"은 13세대 i7로 이해했습니다. CPU는 이 구성에서 결정적이지 않습니다. **RAM 용량**이 상위 모델 가능 여부를 정합니다.
- 속도 수치는 추정치입니다. 실제 수치는 18단계에서 직접 확인하세요.
- "한글 지원이 가장 좋은 모델"은 업무 유형마다 다릅니다. 오픈 라이선스이면서 8GB에 들어가는 모델 중에는 Qwen 3.5 9B가 무난한 선택이지만, **최종 판단은 17단계처럼 실제 업무 문장으로 비교해서** 하세요.
- 다운로드 주소는 특정 버전(고정 리비전)을 가리키도록 적었습니다. 그래서 나중에 받아도 같은 파일이 나오고, 해시 값도 그대로 유효합니다.
