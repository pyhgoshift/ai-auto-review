# kquant — 한국 주식시장용 규칙 기반 매매 봇 (모의매매 우선)

`../PROMPT_KR.md`("혼자 운용하는 AI 퀀트 데스크")의 `<bot_build>`를 실제 파이썬 코드로 구현한 것이다.
**교육·모의매매용이며 수익을 보장하지 않는다. 실전 전환은 30거래일 모의매매와 go-live 체크리스트 통과 후 사람이 직접 한다.**

## 구조

```
kquant/
├── config.py          설정 로딩 + 실전(live) 승인 3중 잠금
├── data.py            과거 일봉 (FinanceDataReader → pykrx, CSV 캐시) / synthetic(테스트 전용)
├── indicators.py      SMA, ATR, RSI, 실현변동성, 고점 대비 하락률
├── regime.py          국면 판정: 평온/박스권/긴장/급락, 3거래일 확정 + 급락 즉시 전환
├── strategies/        국면별 전략 1파일씩
│   ├── calm.py        추세추종(N일 신고가 돌파 + ATR 트레일링 스톱)
│   ├── ranging.py     역추세(RSI2 과매도, 5일선 회복/최대 보유일 청산)
│   ├── nervous.py     추세추종, 포지션 1/2, 넓은 스톱, 10시 이후 진입
│   └── freefall.py    신규 진입 없음
├── risk.py            주문 전 점검(브레이커) + 포지션 크기
├── ticks.py           KRX 호가단위(주식/ETF)
├── broker/
│   ├── paper.py       로컬 모의 계좌(API 키 불필요)
│   └── kis.py         한국투자증권 KIS REST (기본: 모의투자 서버)
├── disclosure.py      OpenDART 공시 → 매매 금지 목록(CB·BW·유상증자·물적분할 등)
├── notifier.py        텔레그램 알림
├── state.py           상태 JSON(원자적 저장) + 매매 일지 CSV
├── engine.py          장전 준비 → 진입/청산 → 장중 감시 → 장후 정산
├── backtest.py        일봉 백테스트 + 워크포워드(학습→시험→숨김 구간)
├── realtime/          장중 분봉 계층: 상태 엔진·결정 스키마·보정·복기 (아래 절)
└── __main__.py        CLI + 스케줄러
```

## 하루 흐름 (KST, 거래일만)

| 시각 | 작업 | 내용 |
|---|---|---|
| 07:30 | `premarket` | 국면 판정, 공시 필터 갱신, 진입 후보·청산 대상 계산, **아침 보고** 텔레그램 |
| 09:10 | `entries` | 전략 청산 매도 → 신규 매수(지정가, 1틱 위). 긴장 국면이면 10:00에 실행 |
| 09:05~15:15, 5분마다 | `monitor` | 계좌 브레이커(낙폭·당일손실), 보유 종목 스톱 이탈 시 매도 |
| 15:40 | `eod` | 트레일링 스톱 상향, 자산 기록(`var/equity.csv`), **장후 보고** |

## 빠른 시작

```bash
cd bot
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp config.example.yaml config.yaml      # 필요한 값만 수정
cp .env.example .env && chmod 600 .env  # 키 입력 (paper 모드는 비워도 됨)

python -m pytest -q tests               # 1) 단위 테스트
python -m kquant backtest --demo        # 2) 가상 데이터로 파이프라인 점검 (성과 아님)
python -m kquant backtest               # 3) 실제 데이터 워크포워드 → var/exam_report.md
python -m kquant job premarket          # 4) 아침 보고 1회 실행
python -m kquant run                    # 5) 상주 실행 (서버에서는 systemd)
python -m kquant status                 # 상태 확인
python -m kquant resume --confirm       # 비상정지 후 수동 재개
```

`mode`는 단계적으로 올린다: `paper`(로컬) → `kis_mock`(한국투자 모의투자 30거래일) → `live`(승인 후).

## 장중(분봉) 계층 — `kquant/realtime/` (`../PROMPT_KR_v2_agent.md`의 반사 계층)

```
KIS WebSocket(체결 H0STCNT0·호가 H0STASP0) ─▶ events ─▶ state_engine ─▶ scorer(+보정기, +선택 LLM)
      │ (원본 이벤트 기록 var/realtime/ticks_*.jsonl)        │ 1분봉·스냅샷(≤400토큰)   │ Decision(JSON Schema)
      ▼                                                    ▼                          ▼
   replay 재생 ◀──────────────────────────────  schema.entry_gate → size_qty → risk.pre_order_check → broker
                                                                    └▶ escalation(상위 검토) / brier(16:30 복기)
```

| 파일 | 역할 |
|---|---|
| `events.py` | Trade·Book·Status 이벤트, JSONL 직렬화(리플레이용) |
| `bars.py` | 체결 → 1분봉. 경계를 지난 다음 이벤트가 와야 봉이 닫힘, 역행·늦은 체결은 버림 |
| `kis_ws.py` | KIS 실시간 파서(순수 함수, 테스트됨)와 비동기 구독 클라이언트(PINGPONG 응답) |
| `state_engine.py` | 봉 마감 시점 스냅샷: 중간가, 스프레드(틱), 5호가 불균형, 체결강도, VWAP 괴리, 5·30분 수익률, 5/20MA, 거래량비, 실현변동성, 1분 ATR, 상·하한가 거리, VI 등 플래그, 보유·당일손익·낙폭 |
| `schema.py` | 결정 스키마(JSON Schema, 추가 필드 금지), 진입 게이트, ¼켈리·1%·20% 사이징, 상위 검토 판정 |
| `scorer.py` | 결정론적 코드 점수기 + 플랫(Platt) 확률 보정기(표본 200건 이상일 때만) |
| `llm_judge.py` | 선택: Claude Haiku 5.5 심사기(구조화 출력, 8초 시간 초과, 실패 시 코드 판단) |
| `brier.py` | 예측·봉·체결 기록, 30분 뒤 비용 차감 수익으로 라벨, 브라이어 점수·신뢰도 구간 보고서 |
| `loop.py` | 장중 러너(진입·스톱·15:10 당일 청산·잔고 대조·비상정지), 가상 이벤트 생성기 |
| `cli.py` | `intraday`(실시간/`--replay`/`--demo`), `review`(복기, `--fit` 보정기 재학습) |

```bash
python -m kquant intraday --demo           # 가상 체결로 파이프라인 점검 (var/demo_intraday, 성과 아님)
python -m kquant intraday                  # mode: kis_mock → KIS 실시간 구독, 원본 이벤트 기록
python -m kquant intraday --replay var/realtime/ticks_2026-12-14.jsonl   # 기록 재생(paper)
python -m kquant review                    # 16:30 장후 복기 → var/review_YYYY-MM-DD.md
python -m kquant review --fit              # (사람이 주 1회) 누적 라벨로 확률 보정기 재학습
```

**진입 조건(모두 코드)**: direction=long, setup_quality≥2, confidence>0.80, flow_alert=거짓, risk_state=safe,
regime≠freefall, **확률 보정 완료**, 진입 시간 09:30~14:30, 같은 날 청산한 종목 아님, 일봉 전략 보유 종목 아님
→ 그다음 기존 `risk.pre_order_check`(낙폭 15%·당일손실 3%·거래당 1%·비중 20%·지정가·주문시간·시세 60초·금지목록·정지 스위치).

**섀도 모드가 기본이다.** 보정기가 없으면 confidence는 '점수'일 뿐 확률이 아니므로 진입하지 않고 예측만 기록한다.
모의투자에서 라벨 200건 이상이 쌓이고 `review`의 브라이어 점수가 기준선(항상 평균 비율로 예측)보다 나아진 뒤에
사람이 `review --fit`으로 보정기를 만든다. `--demo` 결과에서 브라이어가 기준선보다 나쁜 것은 정상이다
(점수기 가중치는 출발점일 뿐이고, 가상 데이터에는 우위가 없다).

**LLM은 위험을 늘릴 수 없다.** `use_llm: true`여도 코드가 후보로 본 종목에만 호출하고, direction은 둘 다 long일 때만 long,
setup_quality·confidence는 작은 값, flow_alert는 OR로 합친다. regime·risk_state·사이징·주문은 항상 코드가 정한다.
인증은 `ant auth login` 또는 `.env`의 `ANTHROPIC_API_KEY`(코드·로그에 쓰지 말 것).

**의도적 해석**
- "confidence<0.60이면 상위 검토"는 **보유 중이거나 long 판단인 종목**에만 적용한다. 관망 종목의 낮은 확신은 정상이라 매 봉 검토를 올리면 경보가 무의미해진다. 해당 종목만 그날 신규 진입을 멈춘다.
- freefall·서킷브레이커·사이드카는 시장 전체 신규 진입을 멈추고 `var/realtime/esc_*.jsonl`에 스냅샷과 판단을 남긴다. Opus 검토는 자동 호출하지 않는다(비용·통제). Claude Code 세션에서 이 파일을 읽어 사람이 판단한다.
- 켈리는 '스톱까지 손실 = 1'로 본 위험 비율 f* = p − (1−p)/b 로 계산하고 ¼만 쓴다. b(payoff_ratio 1.5)는 추정치이므로 복기 체결 데이터로 갱신해야 한다.
- 장중 외국인·기관 수급은 지연·추정치라 스냅샷에 넣지 않는다(`"flow":"est-n/a"`).

**장중 계층 미검증·한계**
- KIS WebSocket URL·TR 코드·**필드 위치**(`kis_ws.py` 상단 상수)는 공식 문서와 대조 전이다. 틀리면 파싱 실패로 메시지를 버린다(잘못된 숫자로 주문하지 않음).
- 체결통보(H0STCNI0, 암호화) 미구독 → 매 봉 잔고 대조로 체결을 확인하고, 2분간 잔고에 안 잡히면 미체결로 보고 취소한다.
- VI·서킷브레이커·사이드카·투자경고는 `Status` 이벤트로 받도록 되어 있으나, 이를 실시간으로 내보내는 KIS TR 연결은 아직 없다(현재는 리플레이·테스트로만 검증). 실제 운용 전 연결 필수.
- 전일 종가는 현재가÷(1+등락률)로 근사한다 → 상·하한가 거리가 1틱 정도 틀릴 수 있다.
- 종목당 구독 2건이므로 KIS 세션 구독 한도 안에서 종목 수를 정하라.

## 안전장치

| 장치 | 동작 |
|---|---|
| 주문 전 점검 (`risk.pre_order_check`) | 최대 낙폭 15%, 당일 손실 3%, 거래당 리스크 1%, 종목 비중 20%, 보유 종목 수, 스톱 존재, 시세 60초 이내, 주문 시간 09:05~15:15, 매매 금지 종목, 당일 ±25% 초과, 지정가만 |
| 비상정지 | 안전 항목 실패 → 미체결 취소, 봇 정지, 텔레그램 경보. **정지 중에도 손절 매도는 실행** |
| 수동 재개 | `resume --confirm`만 정지를 푼다 (자동 해제 없음) |
| 실전 3중 잠금 | `KQUANT_LIVE_APPROVED=yes` + `LIVE_APPROVED` 파일 + 실전 `KIS_BASE_URL` 모두 필요. 실전 주소는 코드에 없음 |
| 비밀값 | `.env`에만 보관, 로그·알림에 출력하지 않음, 토큰 파일 권한 600 |

### 원 프롬프트와 다르게 구현한 점 (의도적)
- 원문은 "점검 항목 하나라도 실패하면 정지"였지만, **종목 필터 항목**(매매 금지 종목, 급등락, 비중·종목 수 한도)까지 정지로 처리하면 정상적인 걸러내기만으로 봇이 매일 멈춘다. 그래서 이 항목들은 **해당 주문만 건너뛰고 기록**한다. 계좌·데이터·스톱·시간 관련 **안전 항목**은 원문대로 정지한다.
- 백테스트에서 최대 낙폭 도달 시 전량 청산 후 매매를 중지한다(수동 재개 전 정지를 보수적으로 가정).

## 실행 전 반드시 확인할 것 (미검증 항목)
이 코드는 단위 테스트(가짜 응답)와 가상 데이터로만 검증했다. **실제 KIS 서버, OpenDART, 시세 소스에는 연결해 보지 않았다.**
1. `broker/kis.py`의 **TR ID 표와 응답 필드명**(`stck_prpr`, `iscd_stat_cls_code`, `mrkt_warn_cls_code`, `vi_cls_code`, `dnca_tot_amt`, `tot_evlu_amt` 등)을 KIS Developers 공식 문서와 대조
2. 모의투자 계좌로 `python -m kquant job premarket` → 1주 매수/매도 왕복 → 체결 내역과 `var/journal.csv` 대사
3. 예수금(D+2 정산) 기준과 주문 가능 금액 차이 확인
4. ETF 호가단위·증권거래세 면제, 2026년 주식 거래세 0.20%를 실행 시점 규정으로 재확인
5. `exchange_calendars`의 XKRX 휴장일이 임시공휴일을 반영하는지 확인(아니면 `schedule.extra_holidays`에 추가)

## 알려진 한계
- `paper` 모드는 **일봉 종가를 현재가로 쓰는** 단순 시뮬레이터다. 장중 체결 현실성은 `kis_mock`에서 검증한다.
- 미체결 주문은 당일 장 마감 후 상태에서 지운다(실제로는 증권사에서 자동 소멸). 부분 체결은 다음 `monitor`의 잔고 동기화로 반영된다.
- 국면 판정은 일봉 기반이라 장중 급변을 늦게 잡는다. 서킷브레이커·사이드카 즉시 전환(`classify(..., emergency=True)`)을 쓰려면 별도 감지 소스가 필요하다.
- 전략은 널리 알려진 단순 규칙이다. 워크포워드에서 **불합격하는 것이 정상적인 결과일 수 있다.**
