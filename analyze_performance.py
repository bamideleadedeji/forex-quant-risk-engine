import os
from datetime import datetime, timezone
import pandas as pd
import MetaTrader5 as mt5
from config.credentials import load_platform_config
from market_data.live_data import connect_mt5_with_retry
from analytics.performance import summarize_closed_deals, summarize_by_symbol
from analytics.regime_attribution import backfill_audit_regime_and_pnl, compute_trade_excursions_and_duration

CALIBRATION_TRADE_CUTOFF = 36

def generate_audit_report():
    cfg = load_platform_config()
    base_dir = cfg["base_dir"]
    if not connect_mt5_with_retry(cfg, wait_seconds=10):
        return

    acc = mt5.account_info()
    deals = mt5.history_deals_get(datetime(2024, 1, 1, tzinfo=timezone.utc), datetime.now(timezone.utc)) or mt5.history_deals_get(0, 2147483647) or []
    excursion_map = compute_trade_excursions_and_duration(deals) if deals else {}
    mt5.shutdown()

    rows = []
    ticket_pnl_map: dict[int, float] = {}
    for d in sorted(deals, key=lambda x: getattr(x, "time", 0)):
        if getattr(d, "entry", 0) == 1 and getattr(d, "type", -1) in (0, 1) and getattr(d, "symbol", ""):
            net = float(d.profit) + float(getattr(d, "swap", 0.0)) + float(getattr(d, "commission", 0.0))
            pos_id = int(getattr(d, "position_id", 0) or 0)
            if pos_id > 0:
                ticket_pnl_map[pos_id] = round(ticket_pnl_map.get(pos_id, 0.0) + net, 2)
            rows.append({
                "time": int(getattr(d, "time", 0)),
                "position_id": pos_id,
                "symbol": d.symbol,
                "volume": float(d.volume),
                "profit": net,
            })

    if not rows:
        print("MT5 returned 0 deals (terminal history cache not loaded); preserving existing audit report.")
        return

    df = pd.DataFrame(rows)
    stats = summarize_closed_deals(df, initial_balance=10000.0)
    sym_df = summarize_by_symbol(df)

    audit_csv = os.path.join(base_dir, "fqre_rich_audit.csv")
    enriched_audit = backfill_audit_regime_and_pnl(audit_csv, ticket_pnl_map)
    regime_df = pd.DataFrame()
    sym_regime_df = pd.DataFrame()
    if not enriched_audit.empty and "Market_Regime" in enriched_audit.columns and "Realized_PnL_USD" in enriched_audit.columns:
        matched = enriched_audit.dropna(subset=["Realized_PnL_USD"]).copy()
        matched["Realized_PnL_USD"] = pd.to_numeric(matched["Realized_PnL_USD"], errors="coerce")
        matched = matched.dropna(subset=["Realized_PnL_USD"])
        if not matched.empty:
            regime_df = summarize_by_symbol(
                matched.rename(columns={"Market_Regime": "symbol", "Realized_PnL_USD": "profit"})
            ).rename(columns={"Symbol": "Market_Regime"})
            matched["Sym_x_Regime"] = matched["Symbol"].astype(str) + " | " + matched["Market_Regime"].astype(str)
            sym_regime_df = summarize_by_symbol(
                matched.rename(columns={"Sym_x_Regime": "symbol", "Realized_PnL_USD": "profit"})
            ).rename(columns={"Symbol": "Symbol_x_Regime"})

    lines = [
        "========================================================================",
        "FOREX QUANT RISK ENGINE (FQRE v3.4) - EXECUTIVE PERFORMANCE AUDIT REPORT",
        "========================================================================",
        f"Generated UTC  : {pd.Timestamp.now('UTC').strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"Account        : #{acc.login} ({acc.server})",
        f"Balance / Eq   : ${acc.balance:,.2f} / ${acc.equity:,.2f}",
        f"Closed Trades  : {stats['trades']} | Win Rate: {stats['win_rate_pct']:.1f}% | Profit Factor: {stats['profit_factor']:.2f}",
        f"Net Realized   : ${stats['net_pnl']:,.2f} | Expectancy: ${stats.get('expectancy_usd', 0.0):+.2f}/trade | Payoff: {stats.get('payoff_ratio', 0.0):.2f}x",
        f"Sharpe (Ann.)  : {stats['sharpe']:.2f} | Max DD: {stats['max_dd_pct']:.2f}%",
    ]

    if excursion_map:
        ex_df = pd.DataFrame(excursion_map.values())
        win_ex = ex_df[ex_df["net_pnl"] > 0]
        loss_ex = ex_df[ex_df["net_pnl"] < 0]
        lines.append(
            f"Trade Duration : Avg Win {win_ex['duration_hrs'].mean() if not win_ex.empty else 0.0:.1f}h vs Avg Loss {loss_ex['duration_hrs'].mean() if not loss_ex.empty else 0.0:.1f}h | "
            f"Avg MFE: {ex_df['mfe_pips'].mean():.1f}p | Avg MAE: {ex_df['mae_pips'].mean():.1f}p"
        )

    if len(df) > CALIBRATION_TRADE_CUTOFF:
        post_df = df.iloc[CALIBRATION_TRADE_CUTOFF:].reset_index(drop=True)
        post_stats = summarize_closed_deals(post_df, initial_balance=float(acc.balance) - post_df["profit"].sum())
        lines.extend([
            "",
            f"--- POST-CALIBRATION REGIME (TRADES #{CALIBRATION_TRADE_CUTOFF + 1}-#{len(df)}) ---",
            f"Calibrated Run : {post_stats['trades']} trades | Win Rate: {post_stats['win_rate_pct']:.1f}% | Profit Factor: {post_stats['profit_factor']:.2f} | "
            f"Expectancy: ${post_stats.get('expectancy_usd', 0.0):+.2f}/trade | Net: ${post_stats['net_pnl']:+,.2f}",
        ])

    lines.extend([
        "",
        "--- PER-SYMBOL PERFORMANCE BREAKDOWN (ALL-TIME) ---",
        sym_df.to_string(index=False) if not sym_df.empty else "No closed trades recorded yet.",
    ])

    if not regime_df.empty:
        lines.extend([
            "",
            "--- MARKET REGIME ATTRIBUTION (TICKET-LINKED AUDITED TRADES) ---",
            regime_df.to_string(index=False),
        ])

    if not sym_regime_df.empty:
        lines.extend([
            "",
            "--- SYMBOL x MARKET REGIME MATRIX (TICKET-LINKED AUDITED TRADES) ---",
            sym_regime_df.to_string(index=False),
        ])

    lines.append("========================================================================")

    report_text = "\n".join(lines) + "\n"
    with open(os.path.join(base_dir, "execution_audit_report.txt"), "w", encoding="utf-8") as rf:
        rf.write(report_text)
    print(report_text)

if __name__ == "__main__":
    generate_audit_report()
