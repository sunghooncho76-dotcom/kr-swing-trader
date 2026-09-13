"""공용 유틸: 로거, KST 시간, REST 호출 유량 제한기(throttle)."""
from __future__ import annotations

import logging
import threading
import time
from collections import deque
from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))


def get_logger(name: str = "trader") -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        h = logging.StreamHandler()
        fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                                datefmt="%Y-%m-%d %H:%M:%S")
        h.setFormatter(fmt)
        logger.addHandler(h)
        logger.setLevel(logging.INFO)
    return logger


def now_kst() -> datetime:
    return datetime.now(KST)


def today_kst_str() -> str:
    return now_kst().strftime("%Y%m%d")


class RateLimiter:
    """초당 N건으로 제한하는 슬라이딩 윈도우 유량 제한기(스레드 안전).

    KIS 실전 REST 한도는 초당 20건. 여유를 두어 기본 8건으로 운영하고,
    한도 초과 시 다음 슬롯이 열릴 때까지 잠깐 대기한다.
    """

    def __init__(self, calls_per_sec: int = 8):
        self.capacity = max(1, calls_per_sec)
        self._times: deque[float] = deque()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        with self._lock:
            now = time.monotonic()
            # 1초보다 오래된 기록 제거
            while self._times and now - self._times[0] >= 1.0:
                self._times.popleft()
            if len(self._times) >= self.capacity:
                sleep_for = 1.0 - (now - self._times[0])
                if sleep_for > 0:
                    time.sleep(sleep_for)
                now = time.monotonic()
                while self._times and now - self._times[0] >= 1.0:
                    self._times.popleft()
            self._times.append(time.monotonic())
