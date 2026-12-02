import numpy as np
import pandas as pd


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    work = df.copy()
    alpha = 1.0 / 14.0
    work["ema20"] = work["close"].ewm(span=20, adjust=False).mean()
    work["ema50"] = work["close"].ewm(span=50, adjust=False).mean()

    delta = work["close"].diff()
    gain = delta.clip(lower=0.0).ewm(alpha=alpha, adjust=False).mean()
    loss = (-delta.clip(upper=0.0)).ewm(alpha=alpha, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    work["rsi"] = 100.0 - (100.0 / (1.0 + rs))

    tr = pd.concat(
        [
            work["high"] - work["low"],
            (work["high"] - work["close"].shift()).abs(),
            (work["low"] - work["close"].shift()).abs(),
        ],
        axis=1,
    ).max(axis=1)
    work["atr14"] = tr.ewm(alpha=alpha, adjust=False).mean()
    atr_base = work["atr14"].rolling(50, min_periods=20).mean().replace(0, np.nan)
    work["atr_ratio"] = work["atr14"] / atr_base

    up_move, down_move = work["high"].diff(), -work["low"].diff()
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    plus_di = 100.0 * pd.Series(plus_dm, index=work.index).ewm(alpha=alpha, adjust=False).mean() / work["atr14"].replace(0, np.nan)
    minus_di = 100.0 * pd.Series(minus_dm, index=work.index).ewm(alpha=alpha, adjust=False).mean() / work["atr14"].replace(0, np.nan)
    dx = 100.0 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    work["plus_di"], work["minus_di"], work["adx14"] = plus_di, minus_di, dx.ewm(alpha=alpha, adjust=False).mean()
    return work


def generate_ensemble_signal(df: pd.DataFrame, min_adx: float = 20.0, df_h4: pd.DataFrame | None = None) -> dict:
    if symbol.upper().startswith("EURUSD"):
        min_adx = max(float(min_adx), 24.0)
    eff_adx = float(min_adx)
    if df.empty or len(df) < 60:
        return {"signal": "HOLD", "confidence": 0.0, "atr14": 0.0, "adx14": 0.0, "rsi": 50.0, "reason": "Insufficient bars"}

    comp = compute_indicators(df)
    ind = comp.iloc[-2]
    prev = comp.iloc[-3]

    close_px, ema20, ema50 = float(ind["close"]), float(ind["ema20"]), float(ind["ema50"])
    adx = float(ind["adx14"]) if pd.notna(ind["adx14"]) else 0.0
    rsi = float(ind["rsi"]) if pd.notna(ind["rsi"]) else 50.0
    atr = float(ind["atr14"]) if pd.notna(ind["atr14"]) else 0.0
    atr_ratio = float(ind["atr_ratio"]) if pd.notna(ind["atr_ratio"]) else 1.0
    p_di = float(ind["plus_di"]) if pd.notna(ind["plus_di"]) else 0.0
    m_di = float(ind["minus_di"]) if pd.notna(ind["minus_di"]) else 0.0

    if atr <= 0:
        return {"signal": "HOLD", "confidence": 0.0, "atr14": 0.0, "adx14": round(adx, 1), "rsi": round(rsi, 1), "reason": "Zero ATR"}
    if atr_ratio > 2.3 or atr_ratio < 0.40:
        return {"signal": "HOLD", "confidence": 0.0, "atr14": atr, "adx14": round(adx, 1), "rsi": round(rsi, 1), "reason": f"Vol regime out of bounds (ATR_ratio={atr_ratio:.2f})"}

    h4_bias = "NEUTRAL"
    if df_h4 is not None and not df_h4.empty and len(df_h4) >= 55:
        h4_ind = compute_indicators(df_h4).iloc[-2]
        h4_close, h4_ema20, h4_ema50 = float(h4_ind["close"]), float(h4_ind["ema20"]), float(h4_ind["ema50"])
        if h4_close > h4_ema50 and h4_ema20 >= h4_ema50 * 0.999:
            h4_bias = "BULL"
        elif h4_close < h4_ema50 and h4_ema20 <= h4_ema50 * 1.001:
            h4_bias = "BEAR"

    # Regime 1: Volatility-Normalized Trend Continuation
    if adx >= eff_adx:
        if close_px > ema20 > ema50 and p_di > m_di and 42.0 <= rsi <= 74.0:
            if h4_bias == "BEAR":
                return {"signal": "HOLD", "confidence": 0.0, "atr14": atr, "adx14": round(adx, 1), "rsi": round(rsi, 1), "reason": "Blocked: H1 Bullish vs H4 Bearish"}
            conf = min(0.95, round(0.64 + (adx - eff_adx) * 0.014, 2))
            return {"signal": "BUY", "confidence": conf, "atr14": atr, "adx14": round(adx, 1), "rsi": round(rsi, 1), "reason": f"Trend BUY (ADX={adx:.1f}, RSI={rsi:.1f}, H4={h4_bias})"}

        if close_px < ema20 < ema50 and m_di > p_di and 26.0 <= rsi <= 58.0:
            if h4_bias == "BULL":
                return {"signal": "HOLD", "confidence": 0.0, "atr14": atr, "adx14": round(adx, 1), "rsi": round(rsi, 1), "reason": "Blocked: H1 Bearish vs H4 Bullish"}
            conf = min(0.95, round(0.64 + (adx - eff_adx) * 0.014, 2))
            return {"signal": "SELL", "confidence": conf, "atr14": atr, "adx14": round(adx, 1), "rsi": round(rsi, 1), "reason": f"Trend SELL (ADX={adx:.1f}, RSI={rsi:.1f}, H4={h4_bias})"}

    # Regime 2: H4-Aligned EMA20 Pullback Resumption
    pb_adx = max(16.5, eff_adx - 3.5)
    if adx >= pb_adx and h4_bias in ("BULL", "BEAR"):
        prev_rsi = float(prev["rsi"]) if pd.notna(prev["rsi"]) else 50.0
        if h4_bias == "BULL" and close_px > ema20 > ema50 and p_di > m_di and 40.0 <= rsi <= 68.0:
            if float(prev["low"]) <= float(prev["ema20"]) * 1.0005 or prev_rsi < 48.0:
                conf = min(0.90, round(0.60 + (adx - pb_adx) * 0.012, 2))
                return {"signal": "BUY", "confidence": conf, "atr14": atr, "adx14": round(adx, 1), "rsi": round(rsi, 1), "reason": f"Pullback BUY (ADX={adx:.1f}, RSI={rsi:.1f}, H4=BULL)"}

        if h4_bias == "BEAR" and close_px < ema20 < ema50 and m_di > p_di and 32.0 <= rsi <= 60.0:
            if float(prev["high"]) >= float(prev["ema20"]) * 0.9995 or prev_rsi > 52.0:
                conf = min(0.90, round(0.60 + (adx - pb_adx) * 0.012, 2))
                return {"signal": "SELL", "confidence": conf, "atr14": atr, "adx14": round(adx, 1), "rsi": round(rsi, 1), "reason": f"Pullback SELL (ADX={adx:.1f}, RSI={rsi:.1f}, H4=BEAR)"}

    return {"signal": "HOLD", "confidence": 0.0, "atr14": atr, "adx14": round(adx, 1), "rsi": round(rsi, 1), "reason": f"No setup (ADX={adx:.1f}, RSI={rsi:.1f}, H4={h4_bias})"}

