import os
import pandas as pd

def classify_market_regime(adx14: float, atr14: float, entry_price: float) -> str:
    """Tags each evaluation into one of 4 ADX x Normalized-ATR volatility regimes."""
    adx = float(adx14 or 0.0)
    px = float(entry_price or 0.0)
    atr_pct = (float(atr14 or 0.0) / px) if px > 0 else 0.0
    trend_tag = "TREND" if adx >= 25.0 else "RANGE"
    vol_tag = "HIGH_VOL" if atr_pct >= 0.0012 else "LOW_VOL"
    return f"{trend_tag}_{vol_tag}"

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
