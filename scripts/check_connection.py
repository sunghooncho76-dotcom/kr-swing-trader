"""연결 점검: .env 설정 확인 → KIS 토큰 발급 → 삼성전자 현재가/일봉/수급 → DART 샘플.

실행:  python scripts/check_connection.py
모의투자 키로 먼저 확인하세요(.env 의 KIS_IS_PAPER=true).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import CFG                       # noqa: E402
from src.kis_client import KISClient         # noqa: E402
from src.dart_client import DartClient       # noqa: E402
from src.utils import today_kst_str          # noqa: E402

SAMPLE = "005930"  # 삼성전자


def main() -> None:
    print(f"== 환경 ==  ({'모의투자' if CFG.is_paper else '실전'})  {CFG.kis_base_url}")
    problems = CFG.validate()
    if problems:
        print("[!] 설정 문제:", "; ".join(problems))
        print("    .env 파일을 .env.example 참고해 채워주세요.")
        return

    kis = KISClient()
    try:
        kis.get_access_token()
        print("[OK] KIS 토큰 발급")
    except Exception as e:  # noqa: BLE001
        print("[FAIL] KIS 토큰:", e)
        return

    try:
        px = kis.get_current_price(SAMPLE)
        print(f"[OK] 현재가 삼성전자: {px.get('stck_prpr')}원 "
              f"(등락률 {px.get('prdy_ctrt')}%)")
    except Exception as e:  # noqa: BLE001
        print("[FAIL] 현재가:", e)

    try:
        end = today_kst_str()
        start = "20260101"
        bars = kis.get_daily_ohlcv(SAMPLE, start, end)
        print(f"[OK] 일봉 {len(bars)}건 수신 (최근일 {bars[0].get('stck_bsop_date') if bars else '-'})")
    except Exception as e:  # noqa: BLE001
        print("[FAIL] 일봉:", e)

    try:
        flow = kis.get_investor_trend(SAMPLE)
        if flow:
            f0 = flow[0]
            print(f"[OK] 수급 {len(flow)}건 (최근 외국인 순매수 {f0.get('frgn_ntby_qty')}, "
                  f"기관 {f0.get('orgn_ntby_qty')})")
        else:
            print("[OK] 수급 응답(빈 데이터)")
    except Exception as e:  # noqa: BLE001
        print("[FAIL] 수급:", e)

    if CFG.dart_api_key:
        try:
            dart = DartClient()
            items = dart.list_disclosures("20260901", today_kst_str(), page_count=5)
            print(f"[OK] DART 공시 {len(items)}건 (샘플)")
        except Exception as e:  # noqa: BLE001
            print("[FAIL] DART:", e)
    else:
        print("[--] DART_API_KEY 미설정 (건너뜀)")

    print("\n점검 완료.")


if __name__ == "__main__":
    main()
