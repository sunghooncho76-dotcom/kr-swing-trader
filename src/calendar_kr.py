"""한국 증시 거래일/장 세션 판정.

Railway 크론은 UTC로 무조건 발화하므로, 주말·공휴일에는 엔트리포인트가
스스로 no-op 하고 종료해야 한다. is_trading_day()로 게이트한다.

공휴일은 연 1회 갱신이 필요하다(임시공휴일 포함). 아래 2026 목록은 초기값이며,
Phase 2에서 KRX 휴장일 API/피드로 자동 갱신하도록 대체할 것(TODO).
"""
from __future__ import annotations

from datetime import date, datetime, time

from src.utils import KST, now_kst

# 2026년 한국 증시 휴장일(잠정, 확인 필요). 'YYYYMMDD'
KRX_HOLIDAYS_2026 = {
    "20260101",  # 신정
    "20260216", "20260217", "20260218",  # 설 연휴
    "20260302",  # 삼일절 대체(추정) — 확인 필요
    "20260501",  # 근로자의날
    "20260505",  # 어린이날
    "20260525",  # 부처님오신날(추정) — 확인 필요
    "20260606",  # 현충일
    "20260817",  # 광복절 대체(추정) — 확인 필요
    "20260924", "20260925", "20260926",  # 추석 연휴(추정) — 확인 필요
    "20261005",  # 개천절 대체(추정) — 확인 필요
    "20261009",  # 한글날
    "20261225",  # 성탄절
    "20261231",  # 연말 휴장
}

MARKET_OPEN = time(9, 0)
MARKET_CLOSE = time(15, 30)


def is_trading_day(d: date | None = None) -> bool:
    d = d or now_kst().date()
    if d.weekday() >= 5:  # 토(5)/일(6)
        return False
    if d.strftime("%Y%m%d") in KRX_HOLIDAYS_2026:
        return False
    return True


def is_market_open(dt: datetime | None = None) -> bool:
    dt = dt or now_kst()
    if not is_trading_day(dt.date()):
        return False
    return MARKET_OPEN <= dt.time() <= MARKET_CLOSE


def require_trading_day(logger) -> bool:
    """거래일이면 True. 아니면 로그 남기고 False(엔트리포인트가 즉시 종료용)."""
    if is_trading_day():
        return True
    logger.info("오늘은 휴장일 — 작업 없이 종료.")
    return False
