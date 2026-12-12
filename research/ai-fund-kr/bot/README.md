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
