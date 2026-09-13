"""데이터 수집 계층: 일봉 OHLCV + 종목별 수급을 수집해 Parquet로 캐시.

- 일봉: KIS inquire-daily-itemchartprice → 정규화 DataFrame → data/ohlcv/<code>.parquet
- 수급: KIS inquire-investor → 개인/외국인/기관 순매수 → data/flow/<code>.parquet

대량 시계열은 SQLite가 아니라 Parquet에 둔다(백테스트 고속 로드·저비용).
"""
from __future__ import annotations

import pandas as pd

from config import CFG
from src.kis_client import KISClient
from src.utils import get_logger

log = get_logger("data")


def _to_num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s, errors="coerce")


def normalize_ohlcv(raw: list[dict]) -> pd.DataFrame:
    """KIS 일봉 원본 → 표준 컬럼(date, open, high, low, close, volume, value)."""
    if not raw:
        return pd.DataFrame(columns=["date", "open", "high", "low", "close", "volume", "value"])
    df = pd.DataFrame(raw)
    out = pd.DataFrame({
        "date": pd.to_datetime(df["stck_bsop_date"], format="%Y%m%d"),
        "open": _to_num(df["stck_oprc"]),
        "high": _to_num(df["stck_hgpr"]),
        "low": _to_num(df["stck_lwpr"]),
        "close": _to_num(df["stck_clpr"]),
        "volume": _to_num(df["acml_vol"]),
        "value": _to_num(df.get("acml_tr_pbmn", pd.Series([None] * len(df)))),  # 거래대금
    })
    return out.sort_values("date").reset_index(drop=True)


def normalize_flow(raw: list[dict]) -> pd.DataFrame:
    """KIS 투자자매매동향 원본 → 표준 컬럼(date, indi/foreign/inst 순매수 수량)."""
    if not raw:
        return pd.DataFrame(columns=["date", "indi_net", "foreign_net", "inst_net"])
    df = pd.DataFrame(raw)
    out = pd.DataFrame({
        "date": pd.to_datetime(df["stck_bsop_date"], format="%Y%m%d"),
        "indi_net": _to_num(df.get("prsn_ntby_qty", pd.Series([None] * len(df)))),
        "foreign_net": _to_num(df.get("frgn_ntby_qty", pd.Series([None] * len(df)))),
        "inst_net": _to_num(df.get("orgn_ntby_qty", pd.Series([None] * len(df)))),
    })
    return out.sort_values("date").reset_index(drop=True)


def collect_ohlcv(client: KISClient, code: str, start: str, end: str) -> pd.DataFrame:
    raw = client.get_daily_ohlcv(code, start, end)
    df = normalize_ohlcv(raw)
    path = CFG.ohlcv_dir / f"{code}.parquet"
    df.to_parquet(path, index=False)
    log.info("일봉 저장 %s: %d행 → %s", code, len(df), path.name)
    return df


def collect_flow(client: KISClient, code: str) -> pd.DataFrame:
    raw = client.get_investor_trend(code)
    df = normalize_flow(raw)
    path = CFG.flow_dir / f"{code}.parquet"
    df.to_parquet(path, index=False)
    log.info("수급 저장 %s: %d행 → %s", code, len(df), path.name)
    return df


def collect_batch(client: KISClient, codes: list[str], start: str, end: str,
                  with_flow: bool = True) -> None:
    for code in codes:
        try:
            collect_ohlcv(client, code, start, end)
            if with_flow:
                collect_flow(client, code)
        except Exception as e:  # noqa: BLE001
            log.warning("%s 수집 실패: %s", code, e)
