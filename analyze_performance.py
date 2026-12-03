import os
import pandas as pd
import MetaTrader5 as mt5
from config.credentials import load_platform_config
from market_data.live_data import connect_mt5_with_retry
from analytics.performance import summarize_closed_deals, summarize_by_symbol

CALIBRATION_TRADE_CUTOFF = 36  # Trades > 36 reflect v3.4 closed-bar + ATR + 1.0R BE rules


def generate_audit_report():
    cfg = load_platform_config()
    base_dir = cfg["base_dir"]
    if not connect_mt5_with_retry(cfg, wait_seconds=10):
        return

    acc = mt5.account_info()
    deals = mt5.history_deals_get(0, 2147483647) or []
    mt5.shutdown()

    rows = []
    for d in sorted(deals, key=lambda x: getattr(x, "time", 0)):
        if getattr(d, "entry", 0) == 1 and getattr(d, "type", -1) in (0, 1) and getattr(d, "symbol", ""):
            net = float(d.profit) + float(getattr(d, "swap", 0.0)) + float(getattr(d, "commission", 0.0))
            rows.append({
                "time": int(getattr(d, "time", 0)),
                "symbol": d.symbol,
                "volume": float(d.volume),
                "profit": net,
            })

    df = pd.DataFrame(rows)
    stats = summarize_closed_deals(df, initial_balance=10000.0)
    sym_df = summarize_by_symbol(df)

    lines = [
        "========================================================================",
        "FOREX QUANT RISK ENGINE (FQRE v3.4) — EXECUTIVE PERFORMANCE AUDIT REPORT",
        "========================================================================",
        f"Generated UTC  : {pd.Timestamp.now('UTC').strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"Account        : #{acc.login} ({acc.server})",
        f"Balance / Eq   : ${acc.balance:,.2f} / ${acc.equity:,.2f}",
        f"Closed Trades  : {stats['trades']} | Win Rate: {stats['win_rate_pct']:.1f}% | Profit Factor: {stats['profit_factor']:.2f}",
        f"Net Realized   : ${stats['net_pnl']:,.2f} | Sharpe: {stats['sharpe']:.2f} | Max DD: {stats['max_dd_pct']:.2f}%",
    ]

    if len(df) > CALIBRATION_TRADE_CUTOFF:
        post_df = df.iloc[CALIBRATION_TRADE_CUTOFF:].reset_index(drop=True)
        post_stats = summarize_closed_deals(post_df, initial_balance=float(acc.balance) - post_df["profit"].sum())
        lines.extend([
            "",
            f"--- POST-CALIBRATION REGIME (TRADES #{CALIBRATION_TRADE_CUTOFF + 1}–#{len(df)}) ---",
            f"Calibrated Run : {post_stats['trades']} trades | Win Rate: {post_stats['win_rate_pct']:.1f}% | Profit Factor: {post_stats['profit_factor']:.2f} | Net: ${post_stats['net_pnl']:+,.2f}",
        ])

    lines.extend([
        "",
        "--- PER-SYMBOL PERFORMANCE BREAKDOWN (ALL-TIME) ---",
        sym_df.to_string(index=False) if not sym_df.empty else "No closed trades recorded yet.",
        "========================================================================",
    ])

    report_text = "\n".join(lines) + "\n"
    with open(os.path.join(base_dir, "execution_audit_report.txt"), "w", encoding="utf-8") as rf:
        rf.write(report_text)
    print(report_text)


if __name__ == "__main__":
    generate_audit_report()
 
