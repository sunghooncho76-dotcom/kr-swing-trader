"""[크론 엔트리포인트] 익일 지정가 진입.

Railway 크론(UTC) 예: `5 0 * * 1-5`  (KST 09:05)
전일 스캐너가 저장한 '익일 매매계획'을 읽어 지정가 밴드로 진입 주문한다.
반드시 작업 후 종료. Phase 4에서 주문 실행 로직을 채운다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.db import get_engine, init_db              # noqa: E402
from src.calendar_kr import require_trading_day     # noqa: E402
from src.utils import get_logger                     # noqa: E402

log = get_logger("entry")


def main() -> int:
    if not require_trading_day(log):
        return 0
    init_db()
    engine = get_engine()
    try:
        log.info("진입 로직은 Phase 4에서 구현 예정 (계획 조회→지정가 주문)")
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
