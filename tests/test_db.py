"""오프라인 테스트: DB 스키마 생성 + upsert/조회 (네트워크 불필요, SQLite).

실행:  python tests/test_db.py
"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import func, select                       # noqa: E402
from src.db import (get_engine, init_db, upsert_signal,   # noqa: E402
                    upsert_equity, record_param_version,
                    insert_trade, signals, equity_curve, param_versions)

EXPECTED = {"trades", "positions", "orders", "signals",
            "equity_curve", "param_versions", "backtest_runs"}


def test_schema_and_crud() -> None:
    with tempfile.TemporaryDirectory() as d:
        url = f"sqlite:///{Path(d) / 't.sqlite'}"
        tables = set(init_db(url))
        assert EXPECTED <= tables, f"누락 테이블: {EXPECTED - tables}"

        engine = get_engine(url)

        upsert_signal(engine, {
            "date": "20260911", "ticker": "247540", "name": "에코프로비엠",
            "market": "KOSDAQ", "strategy": "A", "score": 92, "rank": 1,
            "passed_gate": True, "entered": True,
            "flow_json": {"foreign_days": 4}, "event_json": {"disclosure": None},
            "reason": "추세눌림목 진입",
        })
        # 같은 (date,ticker,strategy) 재삽입 → 대체(1건 유지)
        upsert_signal(engine, {
            "date": "20260911", "ticker": "247540", "name": "에코프로비엠",
            "market": "KOSDAQ", "strategy": "A", "score": 95, "rank": 1,
            "passed_gate": True, "entered": False, "reason": "재계산",
        })
        upsert_equity(engine, {
            "date": "20260911", "total_equity": 10847300, "cash": 3688450,
            "invested": 7158850, "daily_pnl": 124500, "daily_pnl_pct": 1.16,
            "drawdown_pct": -4.2, "n_positions": 3, "market_regime": "risk_on",
        })
        record_param_version(engine, "A-v1", "A",
                             {"atr_mult": 2.0, "hold_days": 5}, source="manual")
        tid = insert_trade(engine, {
            "ticker": "058470", "name": "리노공업", "market": "KOSDAQ",
            "strategy": "A", "entry_price": 178500, "qty": 13,
            "entry_features": {"rsi": 46, "foreign_net": 120000},
        })

        with engine.connect() as conn:
            n_sig = conn.execute(select(func.count()).select_from(signals)).scalar()
            score = conn.execute(select(signals.c.score)).scalar()
            eq = conn.execute(select(equity_curve.c.total_equity)).scalar()
            pv = conn.execute(select(param_versions.c.params)).scalar()

        assert n_sig == 1, f"시그널 upsert 중복 발생: {n_sig}"
        assert score == 95, "upsert 갱신 실패"
        assert eq == 10847300
        assert pv["atr_mult"] == 2.0    # JSON 컬럼 왕복
        assert tid >= 1
    print("[PASS] test_schema_and_crud")


if __name__ == "__main__":
    test_schema_and_crud()
    print("모든 테스트 통과.")
