"""전역 설정 로더.

.env 파일에서 시크릿을 읽고, 실전/모의 도메인과 경로·상수를 한 곳에서 관리한다.
코드 어디서든 `from config import CFG` 로 접근한다.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:  # python-dotenv 미설치 시에도 환경변수로 동작
    pass

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)


def _as_bool(v: str | None, default: bool = False) -> bool:
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "y", "on")


@dataclass
class Config:
    # --- KIS ---
    kis_app_key: str = field(default_factory=lambda: os.getenv("KIS_APP_KEY", ""))
    kis_app_secret: str = field(default_factory=lambda: os.getenv("KIS_APP_SECRET", ""))
    kis_cano: str = field(default_factory=lambda: os.getenv("KIS_CANO", ""))
    kis_acnt_prdt_cd: str = field(default_factory=lambda: os.getenv("KIS_ACNT_PRDT_CD", "01"))
    is_paper: bool = field(default_factory=lambda: _as_bool(os.getenv("KIS_IS_PAPER"), True))

    # --- DART ---
    dart_api_key: str = field(default_factory=lambda: os.getenv("DART_API_KEY", ""))

    # --- Telegram (Phase 5) ---
    telegram_token: str = field(default_factory=lambda: os.getenv("TELEGRAM_BOT_TOKEN", ""))
    telegram_chat_id: str = field(default_factory=lambda: os.getenv("TELEGRAM_CHAT_ID", ""))

    # --- 경로 ---
    db_path: Path = DATA_DIR / "trading.sqlite"
    token_cache_path: Path = ROOT / "token_cache.json"
    ohlcv_dir: Path = DATA_DIR / "ohlcv"
    flow_dir: Path = DATA_DIR / "flow"

    # --- REST 호출 제한 (실전 초당 20건, 모의는 더 낮음 → 보수적으로 여유) ---
    rest_calls_per_sec: int = 8

    @property
    def database_url(self) -> str:
        """SQLAlchemy 접속 URL.

        Railway 는 DATABASE_URL 환경변수를 주입한다(postgresql://...).
        미설정(로컬 개발) 시 SQLite 파일을 사용한다.
        """
        url = os.getenv("DATABASE_URL", "").strip()
        if url:
            # Railway/Heroku 계열이 주는 postgres:// → SQLAlchemy 표준으로 정규화
            if url.startswith("postgres://"):
                url = "postgresql+psycopg2://" + url[len("postgres://"):]
            elif url.startswith("postgresql://"):
                url = "postgresql+psycopg2://" + url[len("postgresql://"):]
            return url
        return f"sqlite:///{self.db_path}"

    @property
    def on_railway(self) -> bool:
        return bool(os.getenv("RAILWAY_ENVIRONMENT") or os.getenv("RAILWAY_PROJECT_ID"))

    @property
    def kis_base_url(self) -> str:
        # 실전 vs 모의 도메인
        return (
            "https://openapivts.koreainvestment.com:29443"
            if self.is_paper
            else "https://openapi.koreainvestment.com:9443"
        )

    def validate(self) -> list[str]:
        """필수 시크릿 누락을 점검해 문제 목록을 돌려준다(빈 리스트면 정상)."""
        problems = []
        if not self.kis_app_key:
            problems.append("KIS_APP_KEY 누락")
        if not self.kis_app_secret:
            problems.append("KIS_APP_SECRET 누락")
        if not self.kis_cano:
            problems.append("KIS_CANO(계좌 앞 8자리) 누락")
        return problems


CFG = Config()
CFG.ohlcv_dir.mkdir(exist_ok=True)
CFG.flow_dir.mkdir(exist_ok=True)
