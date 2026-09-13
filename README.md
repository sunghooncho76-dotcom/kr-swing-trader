# 코스피·코스닥 스윙 자동매매 시스템

단기 스윙(1~5일) · MDD ~-20% · KIS Open API 기반. GitHub → Railway 배포.
설계 근거는 프로젝트의 `최종설계확정본 v1.0` 문서를 따른다.

> ⚠️ 자동매매는 버그가 곧 손실입니다. **반드시 모의투자(`KIS_IS_PAPER=true`)로 시작**하고,
> 백테스트 → 모의 → 소액 실전 순서로 검증한 뒤에만 자금을 늘리세요.

## 구성

```
신규매매/
├─ config.py              # 환경변수 로더, 실전/모의 도메인, DATABASE_URL, 경로
├─ requirements.txt
├─ .env.example           # → .env 로 복사 후 키 입력 (로컬 개발용)
├─ railway.json           # Railway 빌드/기본 배포(대시보드) 설정
├─ Procfile               # 서비스별 Start Command 참고
├─ .python-version        # 3.11
├─ src/
│  ├─ utils.py            # 로거, KST 시간, 초당 호출 유량 제한기
│  ├─ kis_client.py       # 토큰 발급·캐시, 현재가/일봉/수급 조회
│  ├─ dart_client.py      # DART 공시검색(list.json)
│  ├─ db.py               # SQLAlchemy 스키마(Postgres/SQLite 공용) + 헬퍼
│  ├─ data_layer.py       # 일봉+수급 → Parquet 캐시
│  └─ calendar_kr.py      # 거래일/장세션 판정(휴장일 자동 no-op)
├─ scripts/
│  ├─ init_db.py          # DB 생성
│  ├─ check_connection.py # 연결 점검(토큰·현재가·일봉·수급·DART)
│  ├─ collect_daily.py    # 샘플 종목 수집
│  ├─ run_scanner.py      # [크론] 장마감 후 스캐너
│  ├─ run_entry.py        # [크론] 익일 지정가 진입
│  └─ run_monitor.py      # [크론] 장중 5분 보유 감시
├─ dashboard/
│  └─ app.py              # Streamlit 대시보드(웹 서비스)
└─ tests/
   └─ test_db.py          # 오프라인 스키마 테스트
```

## 로컬 개발 (SQLite)

```bash
python -m venv .venv
.venv\Scripts\activate            # mac/linux: source .venv/bin/activate
pip install -r requirements.txt

copy .env.example .env            # mac/linux: cp .env.example .env
#   .env 에 KIS_APP_KEY / KIS_APP_SECRET / KIS_CANO / DART_API_KEY 입력
#   처음엔 KIS_IS_PAPER=true  (DATABASE_URL 은 비워두면 SQLite 사용)

python scripts/init_db.py           # DB 생성
python scripts/check_connection.py  # [OK] 뜨면 토대 완성
python scripts/collect_daily.py     # 샘플 일봉+수급 수집
python tests/test_db.py             # 오프라인 테스트
```

## Railway 배포

GitHub 레포를 Railway에 연결하면 push 시 자동 배포된다. **한 레포 → 여러 서비스** 구조.

**1) Postgres 추가**: 프로젝트에 Database → PostgreSQL 플러그인 추가. `DATABASE_URL` 이
   자동 주입되며 config가 이를 감지해 Postgres를 쓴다(미설정 시 SQLite).

**2) 환경변수**(각 서비스 Variables): `KIS_APP_KEY`, `KIS_APP_SECRET`, `KIS_CANO`,
   `KIS_ACNT_PRDT_CD`, `KIS_IS_PAPER`, `DART_API_KEY`, (`DATABASE_URL`은 Postgres 참조로 연결).

**3) 서비스 4개** (Start Command / Cron Schedule 은 **UTC** 기준):

| 서비스 | 유형 | Start Command | Cron(UTC) | KST |
|---|---|---|---|---|
| scanner | 크론 | `python scripts/run_scanner.py` | `45 6 * * 1-5` | 15:45 장마감후 |
| entry | 크론 | `python scripts/run_entry.py` | `5 0 * * 1-5` | 09:05 진입 |
| monitor | 크론 | `python scripts/run_monitor.py` | `*/5 0-6 * * 1-5` | 09~15시 5분 |
| dashboard | 웹(상시) | `streamlit run dashboard/app.py --server.port $PORT --server.address 0.0.0.0` | — | — |

> **크론 규칙**: Railway 크론은 UTC, 서비스는 작업 후 **반드시 종료**(엔트리포인트가 그렇게 작성됨),
> 실행이 안 끝나면 다음 회차 스킵, 최소 간격 5분. 주말/공휴일은 `calendar_kr` 가 자동 no-op.

### Railway 유의점
- **임시 파일시스템**: 재배포/크론 재시작 시 로컬 파일 소멸 → 상태는 Postgres에 저장(설계 반영).
  토큰 캐시 파일도 사라지지만 크론은 실행마다 토큰을 재발급하므로 문제 없음.
- **장중 감시**는 웹소켓 상시 워커 대신 **5분 REST 폴링 크론**(스윙엔 충분·저비용). 더 촘촘히
  필요하면 monitor를 상시 워커로 승격.
- 휴장일 목록(`calendar_kr.KRX_HOLIDAYS_2026`)은 연 1회 갱신 필요(Phase 2에서 자동화).

## 데이터
- Postgres(Railway) / SQLite(로컬): 거래·포지션·시그널·자산곡선·파라미터 이력
- Parquet(`data/ohlcv/`, `data/flow/`): 로컬 백테스트용 시계열 캐시
- `.env`·토큰캐시·DB·parquet 는 `.gitignore`(커밋 금지)

## 다음 단계 (Phase 2)
유니버스 필터(거래대금 20억·관리종목 제외) → 전략 게이트(A/B/C) → 수급 오버레이 →
랭커 → `run_scanner` 에 배선. 이어서 백테스트 엔진(Phase 3).
