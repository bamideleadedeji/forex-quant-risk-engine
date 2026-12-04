import os
import pandas as pd
import MetaTrader5 as mt5

def classify_market_regime(adx14: float, atr14: float, entry_price: float) -> str:
    """Tags each evaluation into one of 4 ADX x Normalized-ATR volatility regimes."""
    adx = float(adx14 or 0.0)
    px = float(entry_price or 0.0)
    atr_pct = (float(atr14 or 0.0) / px) if px > 0 else 0.0
    trend_tag = "TREND" if adx >= 25.0 else "RANGE"
    vol_tag = "HIGH_VOL" if atr_pct >= 0.0012 else "LOW_VOL"
    return f"{trend_tag}_{vol_tag}"

def compute_trade_excursions_and_duration(deals: list) -> dict[int, dict]:
    """Computes duration (hours) and M5-bar MAE/MFE (in R-multiples / pips) per closed position_id."""
    entries: dict[int, dict] = {}
    exits: dict[int, dict] = {}
    for d in sorted(deals, key=lambda x: getattr(x, "time", 0)):
        if getattr(d, "type", -1) not in (0, 1) or not getattr(d, "symbol", ""):
            continue
        pos_id = int(getattr(d, "position_id", 0) or 0)
        if pos_id <= 0:
            continue
        entry_flag = getattr(d, "entry", -1)
        if entry_flag == 0 and pos_id not in entries:
            entries[pos_id] = {
                "symbol": d.symbol,
                "side": "BUY" if d.type == 0 else "SELL",
                "entry_time": int(getattr(d, "time", 0)),
                "entry_price": float(getattr(d, "price", 0.0)),
            }
        elif entry_flag == 1:
            net = float(d.profit) + float(getattr(d, "swap", 0.0)) + float(getattr(d, "commission", 0.0))
            prev = exits.get(pos_id, {"exit_time": 0, "net_pnl": 0.0})
            exits[pos_id] = {
                "exit_time": max(prev["exit_time"], int(getattr(d, "time", 0))),
                "net_pnl": round(prev["net_pnl"] + net, 2),
            }

    stats_map: dict[int, dict] = {}
    for pos_id, ex in exits.items():
        en = entries.get(pos_id)
        if not en or ex["exit_time"] <= en["entry_time"]:
            continue
        dur_hrs = round((ex["exit_time"] - en["entry_time"]) / 3600.0, 2)
        pip = 0.01 if "JPY" in en["symbol"] else 0.0001
        mae_pips, mfe_pips = 0.0, 0.0
        try:
            rates = mt5.copy_rates_range(en["symbol"], mt5.TIMEFRAME_M5, en["entry_time"], ex["exit_time"])
            if rates is not None and len(rates) > 0:
                hi = float(max(r["high"] for r in rates))
                lo = float(min(r["low"] for r in rates))
                if en["side"] == "BUY":
                    mfe_pips = round(max(0.0, (hi - en["entry_price"]) / pip), 1)
                    mae_pips = round(max(0.0, (en["entry_price"] - lo) / pip), 1)
                else:
                    mfe_pips = round(max(0.0, (en["entry_price"] - lo) / pip), 1)
                    mae_pips = round(max(0.0, (hi - en["entry_price"]) / pip), 1)
        except Exception:
            pass
        stats_map[pos_id] = {
            "duration_hrs": dur_hrs,
            "mae_pips": mae_pips,
            "mfe_pips": mfe_pips,
            "net_pnl": ex["net_pnl"],
        }
    return stats_map

def backfill_audit_regime_and_pnl(audit_csv_path: str, ticket_pnl_map: dict[int, float]) -> pd.DataFrame:
    """Backfills Market_Regime and Ticket-linked Realized_PnL_USD on fqre_rich_audit.csv."""
    if not os.path.exists(audit_csv_path):
        return pd.DataFrame()
    df = pd.read_csv(audit_csv_path)
    if df.empty:
        return df

    if "Market_Regime" not in df.columns:
        df["Market_Regime"] = ""
    if "Realized_PnL_USD" not in df.columns:
        df["Realized_PnL_USD"] = pd.NA

    for idx, row in df.iterrows():
        if not str(row.get("Market_Regime", "")).strip() or pd.isna(row.get("Market_Regime")):
            df.at[idx, "Market_Regime"] = classify_market_regime(
                row.get("ADX14", 0.0),
                row.get("ATR14", 0.0),
                row.get("Entry_Price", 0.0),
            )
        tkt = int(pd.to_numeric(row.get("Ticket", 0), errors="coerce") or 0)
        if tkt > 0 and tkt in ticket_pnl_map:
            df.at[idx, "Realized_PnL_USD"] = round(float(ticket_pnl_map[tkt]), 2)

    df.to_csv(audit_csv_path, index=False)
    return df
