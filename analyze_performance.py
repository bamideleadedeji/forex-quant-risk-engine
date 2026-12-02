import os
import pandas as pd
import MetaTrader5 as mt5
from config.credentials import load_platform_config
from market_data.live_data import connect_mt5_with_retry
from analytics.performance import summarize_closed_deals, summarize_by_symbol


def generate_audit_report():
    cfg = load_platform_config()
    base_dir = cfg["base_dir"]
    if not connect_mt5_with_retry(cfg, wait_seconds=10):
        return

    acc = mt5.account_info()
    deals = mt5.history_deals_get(0, 2147483647) or []
    mt5.shutdown()

    rows = []
    for d in deals:
        if getattr(d, "entry", 0) == 1 and getattr(d, "symbol", ""):
            net = float(d.profit) + float(getattr(d, "swap", 0.0)) + float(getattr(d, "commission", 0.0))
            rows.append({"symbol": d.symbol, "volume": float(d.volume), "profit": net})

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
        "",
        "--- PER-SYMBOL PERFORMANCE BREAKDOWN ---",
        sym_df.to_string(index=False) if not sym_df.empty else "No closed trades recorded yet.",
        "========================================================================",
    ]
    report_text = "\n".join(lines) + "\n"
    with open(os.path.join(base_dir, "execution_audit_report.txt"), "w", encoding="utf-8") as rf:
        rf.write(report_text)
    print(report_text)


if __name__ == "__main__":
    generate_audit_report()
