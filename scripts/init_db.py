"""DB 초기화: SQLite 스키마 생성.

실행:  python scripts/init_db.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import CFG          # noqa: E402
from src.db import init_db      # noqa: E402


def main() -> None:
    tables = init_db()
    kind = "Postgres" if CFG.database_url.startswith("postgresql") else "SQLite"
    print(f"DB 생성 완료 ({kind})")
    print("테이블:", ", ".join(tables))


if __name__ == "__main__":
    main()
