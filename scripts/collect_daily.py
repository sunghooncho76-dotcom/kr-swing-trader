"""샘플 데이터 수집: 지정 종목의 일봉+수급을 Parquet로 저장.

실행:  python scripts/collect_daily.py
Phase 2에서 유니버스 전체로 확장한다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.kis_client import KISClient        # noqa: E402
from src.data_layer import collect_batch    # noqa: E402
from src.utils import today_kst_str         # noqa: E402

# 샘플: 삼성전자, SK하이닉스, 에코프로비엠, 리노공업, 한미반도체
SAMPLE_CODES = ["005930", "000660", "247540", "058470", "042700"]


def main() -> None:
    kis = KISClient()
    collect_batch(kis, SAMPLE_CODES, start="20260101", end=today_kst_str(), with_flow=True)
    print("수집 완료.")


if __name__ == "__main__":
    main()
