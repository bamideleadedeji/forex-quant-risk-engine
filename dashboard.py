"""
Forex Quant Risk Engine (FQRE v3.4) - Institutional Quant Research & Risk Control House
Dual-Mode Telemetry: Live MT5 Desktop Connection (Local Windows) + Synced MT5 Snapshot (Streamlit Cloud)
"""

import os
import sys
import json
import pandas as pd
import plotly.express as px
import streamlit as st

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = _THIS_DIR if os.path.exists(os.path.join(_THIS_DIR, "analytics")) else os.path.dirname(_THIS_DIR)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from analytics.performance import summarize_closed_deals, summarize_by_symbol

if not st.session_state.get("_fqre_page_configured"):
    st.set_page_config(page_title="Forex Quant Risk Engine (FQRE v3.4)", layout="wide")
    st.session_state["_fqre_page_configured"] = True

head_col, btn_col = st.columns([6, 1])
with head_col:
    st.title("Forex Quant Risk Engine (FQRE v3.4) - Quant Research & Risk Control House")
    st.caption("Wilder Dual-Regime Engine | Exness Account #81908061 | 6 Core USD Majors (2 JPY Watchlist) | Drawdown-Adaptive Sizing | Correlation & FF News Guards")
with btn_col:
    st.write("")
    if st.button("Refresh Telemetry", width="stretch"):
        st.rerun()
st.divider()

snapshot_path = os.path.join(ROOT_DIR, "live_account_snapshot.json")
live_mt5 = None
mode_banner = None
sym_perf_df = pd.DataFrame()
eq_curve_df = pd.DataFrame()

try:
    import MetaTrader5 as mt5
    if mt5.initialize():
        acc = mt5.account_info()
        pos = list(mt5.positions_get() or [])
        deals = sorted(mt5.history_deals_get(0, 2147483647) or [], key=lambda x: getattr(x, "time", 0))
        closed_rows = [
            {
                "time": int(getattr(d, "time", 0)),
                "profit": float(d.profit) + float(getattr(d, "swap", 0.0)) + float(getattr(d, "commission", 0.0)),
                "symbol": d.symbol,
                "volume": float(d.volume),
            }
            for d in deals
            if getattr(d, "entry", 0) == 1 and getattr(d, "symbol", "")
        ]
        closed_df = pd.DataFrame(closed_rows)
        stats = summarize_closed_deals(closed_df, initial_balance=10000.0)
        sym_perf_df = summarize_by_symbol(closed_df)
        if not closed_df.empty:
            eq_curve_df = pd.DataFrame({
                "Trade_No": range(1, len(closed_df) + 1),
                "Symbol": closed_df["symbol"],
                "PnL_USD": closed_df["profit"].round(2),
                "Equity_USD": (10000.0 + closed_df["profit"].cumsum()).round(2),
            })
        live_mt5 = {
            "updated_utc": pd.Timestamp.now("UTC").strftime("%Y-%m-%d %H:%M:%S UTC"),
            "login": acc.login,
            "server": acc.server,
            "balance": float(acc.balance),
            "equity": float(acc.equity),
            "free_margin": float(acc.margin_free),
            "floating_pnl": float(acc.profit),
            "stats": stats,
            "positions": [{"Ticket": p.ticket, "Symbol": p.symbol, "Side": "BUY" if p.type == 0 else "SELL", "Lots": p.volume, "Entry": p.price_open, "Current": p.price_current, "SL": p.sl, "TP": p.tp, "PnL_USD": round(p.profit, 2)} for p in pos],
        }
        mt5.shutdown()
        mode_banner = f"[LIVE] MT5 TERMINAL CONNECTED - Account #{live_mt5['login']} ({live_mt5['server']})"
except Exception:
    live_mt5 = None

if live_mt5 is None and os.path.exists(snapshot_path):
    with open(snapshot_path, "r", encoding="utf-8") as f:
        live_mt5 = json.load(f)
    mode_banner = f"[CLOUD SYNC] GITHUB-SYNCED MT5 TELEMETRY - Account #{live_mt5['login']} ({live_mt5['server']}) | Last Synced: {live_mt5.get('updated_utc', 'N/A')} | Schedule: Mon-Fri 08:02-12:02 & 13:02-20:02 UTC (London/NY H1)"
    if live_mt5.get("equity_curve"):
        eq_curve_df = pd.DataFrame(live_mt5["equity_curve"])
        if {"Symbol", "PnL_USD"}.issubset(eq_curve_df.columns):
            sym_perf_df = summarize_by_symbol(
                eq_curve_df.rename(columns={"Symbol": "symbol", "PnL_USD": "profit"})
            )


def _usd_dir(sym: str, side: str) -> int:
    s = sym.upper()
    is_buy = side.upper() == "BUY"
    if s.startswith("USD"):
        return 1 if is_buy else -1
    if "USD" in s:
        return -1 if is_buy else 1
    return 0


if live_mt5:
    st.success(mode_banner)
    st_m = live_mt5["stats"]
    positions = live_mt5.get("positions", [])
    long_usd = sum(1 for p in positions if _usd_dir(p["Symbol"], p["Side"]) == 1)
    short_usd = sum(1 for p in positions if _usd_dir(p["Symbol"], p["Side"]) == -1)

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Account Balance", f"${live_mt5['balance']:,.2f}")
    c2.metric("Live Equity", f"${live_mt5['equity']:,.2f}", delta=f"Floating: ${live_mt5['floating_pnl']:+,.2f}")
    c3.metric("Portfolio Slots", f"{len(positions)} / 4", delta=f"USD Exp: {max(long_usd, short_usd)}/2")
    c4.metric("Free Margin", f"${live_mt5['free_margin']:,.2f}")
    c5.metric("Closed Win Rate", f"{st_m['win_rate_pct']:.1f}%", delta=f"PF: {st_m['profit_factor']:.2f}")
    c6.metric("Sharpe / Max DD", f"{st_m['sharpe']:.2f}", delta=f"Max DD: {st_m['max_dd_pct']:.2f}%")

rich_csv = os.path.join(ROOT_DIR, "fqre_rich_audit.csv")
legacy_csv = os.path.join(ROOT_DIR, "trade_log.csv")
audit_txt = os.path.join(ROOT_DIR, "execution_audit_report.txt")
log_txt = os.path.join(ROOT_DIR, "bot_execution.log")

rich_df = pd.read_csv(rich_csv) if os.path.exists(rich_csv) else pd.DataFrame()
legacy_df = pd.read_csv(legacy_csv) if os.path.exists(legacy_csv) else pd.DataFrame()

if sym_perf_df.empty and not legacy_df.empty and "Symbol" in legacy_df.columns and "PnL_USD" in legacy_df.columns:
    closed_leg = legacy_df.dropna(subset=["PnL_USD"]).rename(columns={"Symbol": "symbol", "PnL_USD": "profit"})
    sym_perf_df = summarize_by_symbol(closed_leg)

if eq_curve_df.empty and not legacy_df.empty and "PnL_USD" in legacy_df.columns:
    closed_leg = legacy_df.dropna(subset=["PnL_USD"]).reset_index(drop=True)
    if not closed_leg.empty:
        pnl_s = pd.to_numeric(closed_leg["PnL_USD"], errors="coerce").fillna(0.0)
        eq_curve_df = pd.DataFrame({
            "Trade_No": range(1, len(closed_leg) + 1),
            "Symbol": closed_leg.get("Symbol", "N/A"),
            "PnL_USD": pnl_s.round(2),
            "Equity_USD": (10000.0 + pnl_s.cumsum()).round(2),
        })

tab1, tab2, tab3, tab4 = st.tabs([
    "[1] Open Positions & Exposure",
    "[2] Risk Gatekeeper Audit Trail",
    "[3] Symbol Attribution & Ledger",
    "[4] Live Engine Console Log",
])

with tab1:
    if live_mt5 and live_mt5.get("positions"):
        pos_df = pd.DataFrame(live_mt5["positions"])
        st.dataframe(pos_df, width="stretch")
        st.plotly_chart(px.bar(pos_df, x="Symbol", y="PnL_USD", color="Side", title="Open Position Floating PnL ($ USD)"), width="stretch")
    else:
        st.info("No open positions currently active on Account #81908061.")

with tab2:
    st.subheader("FQRE v3.4 Institutional Risk Gatekeeper Trail")
    if not rich_df.empty:
        m1, m2, m3 = st.columns(3)
        filled_cnt = int((rich_df["Status"] == "FILLED").sum()) if "Status" in rich_df.columns else 0
        blocked_cnt = int((rich_df["Status"] == "RISK_BLOCKED").sum()) if "Status" in rich_df.columns else 0
        m1.metric("Logged Signal Evaluations", len(rich_df))
        m2.metric("Orders Filled", filled_cnt)
        m3.metric("Risk-Blocked Signals", blocked_cnt)
        st.dataframe(rich_df.iloc[::-1], width="stretch")
    else:
        st.info("Risk gatekeeper events will appear here automatically on the next trade signal.")

with tab3:
    st.subheader("Per-Symbol Attribution & Cumulative Equity Curve")
    if not sym_perf_df.empty:
        st.dataframe(sym_perf_df, width="stretch")

    col_eq, col_sym = st.columns(2)
    with col_eq:
        if not eq_curve_df.empty:
            start_row = pd.DataFrame([{"Trade_No": 0, "Symbol": "INITIAL", "PnL_USD": 0.0, "Equity_USD": 10000.0}])
            plot_eq = pd.concat([start_row, eq_curve_df], ignore_index=True)
            fig_eq = px.line(
                plot_eq,
                x="Trade_No",
                y="Equity_USD",
                markers=True,
                hover_data=["Symbol", "PnL_USD"],
                title="Cumulative Closed-Trade Equity Curve ($ USD)",
            )
            fig_eq.add_hline(y=10000.0, line_dash="dash", line_color="gray", annotation_text="Initial $10,000")
            st.plotly_chart(fig_eq, width="stretch")

            plot_eq["Peak_USD"] = plot_eq["Equity_USD"].cummax()
            plot_eq["Drawdown_%"] = -(((plot_eq["Peak_USD"] - plot_eq["Equity_USD"]) / plot_eq["Peak_USD"]) * 100.0).round(2)
            fig_dd = px.area(
                plot_eq,
                x="Trade_No",
                y="Drawdown_%",
                hover_data=["Symbol", "Equity_USD", "Peak_USD"],
                title="Underwater Peak-to-Trough Drawdown (%)",
            )
            fig_dd.update_traces(line_color="#ef4444", fillcolor="rgba(239, 68, 68, 0.25)")
            fig_dd.add_hline(y=-8.0, line_dash="dot", line_color="#dc2626", annotation_text="Hard Limit (-8.0%)")
            st.plotly_chart(fig_dd, width="stretch")
        else:
            st.info("Cumulative equity curve will populate after closed trades sync.")

    with col_sym:
        if not sym_perf_df.empty:
            fig_sym = px.bar(
                sym_perf_df,
                x="Symbol",
                y="Net_PnL_$",
                color="Profit_Factor",
                title="Realized Net PnL by Currency Pair ($ USD)",
            )
            st.plotly_chart(fig_sym, width="stretch")

    if os.path.exists(audit_txt):
        with st.expander("Executive Quantitative Performance Audit Report (Synced)", expanded=True):
            with open(audit_txt, "r", encoding="utf-8", errors="ignore") as af:
                st.code(af.read(), language="text")
    if not legacy_df.empty:
        st.subheader("Historical Execution & Fill Ledger (trade_log.csv)")
st.dataframe(legacy_df.iloc[::-1], width="stretch")
with tab4:
    st.subheader("Recent Platform Execution Log (bot_execution.log)")
    if os.path.exists(log_txt):
        with open(log_txt, "r", encoding="utf-8", errors="ignore") as f:
            st.code("".join(f.readlines()[-80:]), language="text")
