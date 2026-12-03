import math
import pandas as pd


def summarize_closed_deals(df: pd.DataFrame, initial_balance: float = 10000.0) -> dict:
    empty_stats = {
        "trades": 0,
        "win_rate_pct": 0.0,
        "profit_factor": 0.0,
        "net_pnl": 0.0,
        "sharpe": 0.0,
        "max_dd_pct": 0.0,
        "expectancy_usd": 0.0,
        "payoff_ratio": 0.0,
    }
    if df is None or df.empty or "profit" not in df.columns:
        return empty_stats

    work = df.copy()
    work["profit"] = pd.to_numeric(work["profit"], errors="coerce")
    work = work.dropna(subset=["profit"])
    if work.empty:
        return empty_stats

    pnl = work["profit"]
    wins = pnl[pnl > 0]
    losses = pnl[pnl < 0]
    gross_win = float(wins.sum())
    gross_loss = float(abs(losses.sum()))
    pf = round(gross_win / gross_loss, 2) if gross_loss > 0 else (99.99 if gross_win > 0 else 0.0)

    avg_win = float(wins.mean()) if not wins.empty else 0.0
    avg_loss = float(abs(losses.mean())) if not losses.empty else 0.0
    payoff = round(avg_win / avg_loss, 2) if avg_loss > 0 else (99.99 if avg_win > 0 else 0.0)

    equity_curve = initial_balance + pnl.cumsum()
    peaks = equity_curve.cummax().clip(lower=initial_balance)
    dd_pct = float(((peaks - equity_curve) / peaks).max() * 100.0)

    # Institutional Daily-Annualized Sharpe Ratio (sqrt(252)) when timestamps exist
    sharpe = 0.0
    if "time" in work.columns and pd.to_numeric(work["time"], errors="coerce").notna().any():
        ts = pd.to_datetime(pd.to_numeric(work["time"], errors="coerce"), unit="s", utc=True, errors="coerce")
        daily_pnl = work.assign(date=ts.dt.date).dropna(subset=["date"]).groupby("date")["profit"].sum()
        if len(daily_pnl) > 1:
            daily_ret = daily_pnl / max(float(initial_balance), 1.0)
            d_std = float(daily_ret.std(ddof=1))
            if d_std > 0:
                sharpe = round((float(daily_ret.mean()) / d_std) * math.sqrt(252), 2)
    if sharpe == 0.0 and len(pnl) > 1:
        std = float(pnl.std(ddof=1))
        if std > 0:
            sharpe = round((float(pnl.mean()) / std) * math.sqrt(min(len(pnl), 252)), 2)

    return {
        "trades": int(len(pnl)),
        "win_rate_pct": round((len(wins) / len(pnl)) * 100.0, 1),
        "profit_factor": pf,
        "net_pnl": round(float(pnl.sum()), 2),
        "sharpe": sharpe,
        "max_dd_pct": round(dd_pct, 2),
        "expectancy_usd": round(float(pnl.mean()), 2),
        "payoff_ratio": payoff,
    }


def summarize_by_symbol(df: pd.DataFrame) -> pd.DataFrame:
    cols = ["Symbol", "Trades", "Wins", "Losses", "Win_Rate_%", "Profit_Factor", "Avg_PnL_$", "Net_PnL_$"]
    if df is None or df.empty or "symbol" not in df.columns or "profit" not in df.columns:
        return pd.DataFrame(columns=cols)

    work = df.copy()
    work["profit"] = pd.to_numeric(work["profit"], errors="coerce").fillna(0.0)
    work = work[work["symbol"].astype(str).str.len() > 0]
    if work.empty:
        return pd.DataFrame(columns=cols)

    rows = []
    for sym, grp in work.groupby("symbol"):
        pnl = grp["profit"]
        wins = pnl[pnl > 0]
        losses = pnl[pnl < 0]
        gw = float(wins.sum())
        gl = float(abs(losses.sum()))
        pf = round(gw / gl, 2) if gl > 0 else (99.99 if gw > 0 else 0.0)
        rows.append({
            "Symbol": str(sym),
            "Trades": int(len(pnl)),
            "Wins": int(len(wins)),
            "Losses": int(len(losses)),
            "Win_Rate_%": round((len(wins) / len(pnl)) * 100.0, 1),
            "Profit_Factor": pf,
            "Avg_PnL_$": round(float(pnl.mean()), 2),
            "Net_PnL_$": round(float(pnl.sum()), 2),
        })

    return pd.DataFrame(rows).sort_values(by="Net_PnL_$", ascending=False).reset_index(drop=True)
 
