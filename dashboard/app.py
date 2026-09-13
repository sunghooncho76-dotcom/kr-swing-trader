"""Streamlit 대시보드 (Railway 웹 서비스, 상시).

Postgres(또는 로컬 SQLite)를 읽어 핵심 현황을 보여준다. 설계 목업의 레이아웃을
실데이터로 구현하는 자리. Phase 5에서 차트·학습 승인 UI를 확장한다.

로컬 실행:  streamlit run dashboard/app.py
Railway :  Start Command = streamlit run dashboard/app.py --server.port $PORT --server.address 0.0.0.0
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pandas as pd            # noqa: E402
import streamlit as st         # noqa: E402
from sqlalchemy import select  # noqa: E402

from src.db import get_engine, init_db, equity_curve, positions, signals  # noqa: E402

st.set_page_config(page_title="스윙 트레이딩 콘솔", page_icon="📈", layout="wide")

init_db()
engine = get_engine()

st.title("스윙 트레이딩 콘솔")
st.caption("KOSPI · KOSDAQ 자동매매 — 수익=빨강 / 손실=파랑 (국내 관례)")


@st.cache_data(ttl=60)
def _load():
    with engine.connect() as conn:
        eq = pd.read_sql(select(equity_curve).order_by(equity_curve.c.date), conn)
        pos = pd.read_sql(select(positions), conn)
        sig = pd.read_sql(
            select(signals).order_by(signals.c.date.desc()).limit(50), conn)
    return eq, pos, sig


eq, pos, sig = _load()

# --- KPI ---
c1, c2, c3, c4 = st.columns(4)
if not eq.empty:
    last = eq.iloc[-1]
    c1.metric("총자산", f"₩{last['total_equity']:,.0f}")
    c2.metric("당일 손익", f"{last['daily_pnl_pct']:+.2f}%")
    c3.metric("현재 MDD", f"{last['drawdown_pct']:.1f}%")
    c4.metric("보유 종목", f"{int(last['n_positions'])} / 3")
else:
    st.info("아직 자산곡선 데이터가 없습니다. 운영을 시작하면 채워집니다.")

# --- 자산 곡선 ---
if not eq.empty:
    st.subheader("자산 곡선")
    st.line_chart(eq.set_index("date")["total_equity"])

# --- 보유 포지션 ---
st.subheader("현재 보유 포지션")
st.dataframe(pos if not pos.empty else pd.DataFrame({"안내": ["보유 없음"]}),
             use_container_width=True)

# --- 최근 시그널 ---
st.subheader("최근 스캔 시그널")
st.dataframe(sig if not sig.empty else pd.DataFrame({"안내": ["시그널 없음"]}),
             use_container_width=True)

st.caption("Phase 5에서 차트·전략별 성과·MFE/MAE·학습 승인 UI로 확장 예정")
