"""[크론 엔트리포인트] 장중 보유종목 감시 (5분 폴링).

Railway 크론(UTC) 예: `*/5 0-6 * * 1-5`  (KST 09:00~15:xx, 5분 간격)
스윙은 틱 반응이 불필요하므로 웹소켓 상시 워커 대신 5분 REST 폴링으로 감시한다.
반드시 작업 후 종료. Phase 4에서 손절/목표/트레일링/시간청산 실행 로직을 채운다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.db import get_engine, init_db, positions   # noqa: E402
from src.calendar_kr import is_market_open          # noqa: E402
from src.utils import get_logger                     # noqa: E402
from sqlalchemy import select                        # noqa: E402

log = get_logger("monitor")


def main() -> int:
    if not is_market_open():
        log.info("장 시간 아님 — 종료")
        return 0
    init_db()
    engine = get_engine()
    try:
        with engine.connect() as conn:
            held = conn.execute(select(positions.c.ticker, positions.c.name)).fetchall()
        log.info("보유 %d종목 감시", len(held))
        # --- Phase 4 에서 채울 자리 ---
        # 각 보유종목 현재가 조회 → 손절/목표/트레일링/시간청산 조건 → 청산 주문
        for row in held:
            log.info("  - %s %s (청산조건 판정: Phase 4)", row.ticker, row.name)
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
