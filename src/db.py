"""DB 계층 — SQLAlchemy Core로 Postgres(Railway)/SQLite(로컬) 양쪽 지원.

접속 URL은 config.CFG.database_url 이 결정한다:
  - Railway: 환경변수 DATABASE_URL (postgresql+psycopg2://...)
  - 로컬:   sqlite:///data/trading.sqlite

설계서 §8 스키마. 대량 시세/수급 시계열은 여기 두지 않고 data_layer(Parquet/별도)로
분리한다. 핵심: trades.entry_features 에 진입 시점 스냅샷(JSON)을 박제.
"""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy import (JSON, Boolean, Column, Float, Integer, MetaData,
                        String, Table, Text, create_engine, func, insert,
                        select, text)
from sqlalchemy.engine import Engine

from config import CFG

metadata = MetaData()

trades = Table(
    "trades", metadata,
    Column("trade_id", Integer, primary_key=True, autoincrement=True),
    Column("ticker", String(20), nullable=False, index=True),
    Column("name", String(80)),
    Column("market", String(10)),            # KOSPI / KOSDAQ
    Column("strategy", String(4)),           # A / B / C
    Column("entry_time", String(32)),
    Column("entry_price", Float),
    Column("qty", Integer),
    Column("exit_time", String(32)),
    Column("exit_price", Float),
    Column("stop_price", Float),
    Column("target_price", Float),
    Column("pnl", Float),
    Column("pnl_pct", Float),
    Column("cost", Float),                    # 세금+수수료
    Column("holding_days", Integer),
    Column("exit_reason", String(20)),        # stop/target/trailing/time
    Column("mfe", Float),
    Column("mae", Float),
    Column("market_regime", String(12)),
    Column("entry_features", JSON),           # 기술/수급/공시/뉴스 스냅샷
    Column("param_version", String(40)),
    Column("created_at", String(32), server_default=func.now()),
)

positions = Table(
    "positions", metadata,
    Column("ticker", String(20), primary_key=True),
    Column("name", String(80)),
    Column("strategy", String(4)),
    Column("qty", Integer),
    Column("avg_price", Float),
    Column("cur_price", Float),
    Column("stop_price", Float),
    Column("target_price", Float),
    Column("entry_time", String(32)),
    Column("param_version", String(40)),
    Column("updated_at", String(32), server_default=func.now()),
)

orders = Table(
    "orders", metadata,
    Column("order_id", Integer, primary_key=True, autoincrement=True),
    Column("ts", String(32)),
    Column("ticker", String(20)),
    Column("side", String(6)),                # buy / sell
    Column("order_type", String(8)),          # limit / market
    Column("price", Float),
    Column("qty", Integer),
    Column("status", String(12)),
    Column("kis_order_no", String(40)),
    Column("raw", Text),
)

signals = Table(
    "signals", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("date", String(8), index=True),
    Column("ticker", String(20)),
    Column("name", String(80)),
    Column("market", String(10)),
    Column("strategy", String(4)),
    Column("score", Float),
    Column("rank", Integer),
    Column("passed_gate", Boolean),
    Column("entered", Boolean),
    Column("flow_json", JSON),                # 수급 요약
    Column("event_json", JSON),               # 공시/뉴스 태그
    Column("reason", Text),
)

equity_curve = Table(
    "equity_curve", metadata,
    Column("date", String(8), primary_key=True),
    Column("total_equity", Float),
    Column("cash", Float),
    Column("invested", Float),
    Column("daily_pnl", Float),
    Column("daily_pnl_pct", Float),
    Column("drawdown_pct", Float),
    Column("n_positions", Integer),
    Column("market_regime", String(12)),
)

param_versions = Table(
    "param_versions", metadata,
    Column("version_id", String(40), primary_key=True),
    Column("created_at", String(32), server_default=func.now()),
    Column("strategy", String(4)),
    Column("params", JSON),
    Column("source", String(12)),             # manual / learned
    Column("status", String(12)),             # shadow / live / retired
    Column("validation", JSON),
    Column("approved_by", String(40)),
)

backtest_runs = Table(
    "backtest_runs", metadata,
    Column("run_id", Integer, primary_key=True, autoincrement=True),
    Column("ts", String(32), server_default=func.now()),
    Column("strategy", String(4)),
    Column("params", JSON),
    Column("period", String(40)),
    Column("cagr", Float),
    Column("mdd", Float),
    Column("sharpe", Float),
    Column("winrate", Float),
    Column("profit_factor", Float),
    Column("n_trades", Integer),
    Column("notes", Text),
)


def get_engine(url: str | None = None) -> Engine:
    url = url or CFG.database_url
    connect_args: dict[str, Any] = {}
    if url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
    return create_engine(url, future=True, pool_pre_ping=True, connect_args=connect_args)


def init_db(url: str | None = None) -> list[str]:
    """모든 테이블 생성(있으면 유지). 테이블 이름 목록 반환."""
    engine = get_engine(url)
    metadata.create_all(engine)
    return sorted(metadata.tables.keys())


# ------------------------------------------------------------- upsert 헬퍼
def _upsert(engine: Engine, table: Table, values: dict, index_elements: list[str]) -> None:
    """dialect별 ON CONFLICT UPSERT (sqlite/postgresql 공통 지원)."""
    if engine.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import insert as _ins
    else:
        from sqlalchemy.dialects.sqlite import insert as _ins
    stmt = _ins(table).values(**values)
    update_cols = {c: stmt.excluded[c] for c in values if c not in index_elements}
    stmt = stmt.on_conflict_do_update(index_elements=index_elements, set_=update_cols)
    with engine.begin() as conn:
        conn.execute(stmt)


def upsert_signal(engine: Engine, rec: dict[str, Any]) -> None:
    # UNIQUE 키가 없는 표라 (date,ticker,strategy) 조합으로 대체키 처리
    with engine.begin() as conn:
        conn.execute(
            signals.delete().where(
                (signals.c.date == rec.get("date")) &
                (signals.c.ticker == rec.get("ticker")) &
                (signals.c.strategy == rec.get("strategy"))
            )
        )
        conn.execute(insert(signals).values(**rec))


def upsert_equity(engine: Engine, rec: dict[str, Any]) -> None:
    _upsert(engine, equity_curve, rec, ["date"])


def upsert_position(engine: Engine, rec: dict[str, Any]) -> None:
    _upsert(engine, positions, rec, ["ticker"])


def record_param_version(engine: Engine, version_id: str, strategy: str,
                         params: dict, source: str = "manual",
                         status: str = "live", validation: dict | None = None,
                         approved_by: str = "") -> None:
    _upsert(engine, param_versions, {
        "version_id": version_id, "strategy": strategy, "params": params,
        "source": source, "status": status, "validation": validation or {},
        "approved_by": approved_by,
    }, ["version_id"])


def insert_trade(engine: Engine, rec: dict[str, Any]) -> int:
    with engine.begin() as conn:
        res = conn.execute(insert(trades).values(**rec))
        return int(res.inserted_primary_key[0])
