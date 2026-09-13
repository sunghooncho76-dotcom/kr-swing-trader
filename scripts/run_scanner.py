"""[크론 엔트리포인트] 장마감 후 스캐너.

Railway 크론(UTC) 예: `45 6 * * 1-5`  (KST 15:45)
반드시 작업 후 종료한다(크론 규칙). Phase 2에서 유니버스→전략게이트→수급→랭커
→ 익일 매매계획 저장 로직을 채운다. 지금은 스택 점검(거래일 게이트·DB·KIS)만.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import CFG                              # noqa: E402
from src.db import get_engine, init_db             # noqa: E402
from src.calendar_kr import require_trading_day    # noqa: E402
from src.utils import get_logger, today_kst_str    # noqa: E402

log = get_logger("scanner")


def main() -> int:
    if not require_trading_day(log):
        return 0
    log.info("스캐너 시작 (%s, %s)", today_kst_str(),
             "Postgres" if CFG.database_url.startswith("postgresql") else "SQLite")
    init_db()
    engine = get_engine()
    try:
        # --- Phase 2 에서 채울 자리 ---
        # 1) 유니버스 갱신  2) 팩터/전략 게이트  3) 수급 오버레이
        # 4) 랭킹→익일 후보  5) signals 저장 + 텔레그램 발송
        log.info("스캔 로직은 Phase 2에서 구현 예정 — 현재는 스택 점검만 수행")
        log.info("DB 연결 정상")
    finally:
        engine.dispose()  # 크론: 리소스 정리 후 종료
    log.info("스캐너 종료")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
