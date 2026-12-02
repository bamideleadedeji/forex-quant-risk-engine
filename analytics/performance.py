import math
import pandas as pd


def summarize_closed_deals(df: pd.DataFrame, initial_balance: float = 10000.0) -> dict:
    if df is None or df.empty or "profit" not in df.columns:
        return {
            "trades": 0,
            "win_rate_pct": 0.0,
            "profit_factor": 0.0,
            "net_pnl": 0.0,
            "sharpe": 0.0,
            "max_dd_pct": 0.0,
        }

    pnl = pd.to_numeric(df["profit"], errors="coerce").dropna()
    if pnl.empty:
        return {
            "trades": 0,
            "win_rate_pct": 0.0,
            "profit_factor": 0.0,
            "net_pnl": 0.0,
            "sharpe": 0.0,
            "max_dd_pct": 0.0,
        }

    wins = pnl[pnl > 0]
    losses = pnl[pnl < 0]
    gross_win = float(wins.sum())
    gross_loss = float(abs(losses.sum()))
    pf = round(gross_win / gross_loss, 2) if gross_loss > 0 else (99.99 if gross_win > 0 else 0.0)

    equity_curve = initial_balance + pnl.cumsum()
    peaks = equity_curve.cummax().clip(lower=initial_balance)
    dd_pct = float(((peaks - equity_curve) / peaks).max() * 100.0)

    std = float(pnl.std(ddof=1)) if len(pnl) > 1 else 0.0
    sharpe = round((float(pnl.mean()) / std) * math.sqrt(len(pnl)), 2) if std > 0 else 0.0

    return {
        "trades": int(len(pnl)),
        "win_rate_pct": round((len(wins) / len(pnl)) * 100.0, 1),
        "profit_factor": pf,
        "net_pnl": round(float(pnl.sum()), 2),
        "sharpe": sharpe,
        "max_dd_pct": round(dd_pct, 2),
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
