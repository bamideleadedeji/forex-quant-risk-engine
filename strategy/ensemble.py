import numpy as np
import pandas as pd


def _wilder_smooth(series: pd.Series, period: int = 14) -> pd.Series:
    return series.ewm(alpha=1.0 / period, adjust=False).mean()


def _compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    high = out["high"].astype(float)
    low = out["low"].astype(float)
    close = out["close"].astype(float)

    out["ema20"] = close.ewm(span=20, adjust=False).mean()
    out["ema50"] = close.ewm(span=50, adjust=False).mean()

    prev_close = close.shift(1)
    tr = pd.concat([
        (high - low).abs(),
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    out["atr14"] = _wilder_smooth(tr, 14)

    up_move = high.diff()
    down_move = -low.diff()
    plus_dm = pd.Series(np.where((up_move > down_move) & (up_move > 0), up_move, 0.0), index=out.index)
    minus_dm = pd.Series(np.where((down_move > up_move) & (down_move > 0), down_move, 0.0), index=out.index)

    tr_smooth = _wilder_smooth(tr, 14).replace(0.0, np.nan)
    plus_di = 100.0 * (_wilder_smooth(plus_dm, 14) / tr_smooth)
    minus_di = 100.0 * (_wilder_smooth(minus_dm, 14) / tr_smooth)
    dx = 100.0 * ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0.0, np.nan))
    out["adx14"] = _wilder_smooth(dx.fillna(0.0), 14)

    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    rs = _wilder_smooth(gain, 14) / _wilder_smooth(loss, 14).replace(0.0, np.nan)
    out["rsi14"] = 100.0 - (100.0 / (1.0 + rs))
    return out


def _h4_bias(df_h4: pd.DataFrame | None) -> str:
    if df_h4 is None or len(df_h4) < 55:
        return "NEUTRAL"
    close = df_h4["close"].astype(float)
    ema20 = close.ewm(span=20, adjust=False).mean().iloc[-1]
    ema50 = close.ewm(span=50, adjust=False).mean().iloc[-1]
    last_c = close.iloc[-1]
    if last_c > ema20 > ema50:
        return "BULL"
    if last_c < ema20 < ema50:
        return "BEAR"
    return "NEUTRAL"


def generate_ensemble_signal(
    df_h1: pd.DataFrame,
    min_adx: float = 20.0,
    df_h4: pd.DataFrame | None = None,
    symbol: str = "",
) -> dict:
    eff_min_adx = max(float(min_adx), 24.0) if str(symbol).upper().startswith("EURUSD") else float(min_adx)

    if df_h1 is None or len(df_h1) < 62:
        return {"signal": "HOLD", "confidence": 0.0, "atr14": 0.0, "adx14": 0.0, "rsi": 50.0, "reason": "Insufficient H1 bars"}

    ind = _compute_indicators(df_h1)
    # Use last CLOSED H1 bar (-2) and prior closed bar (-3) to avoid unclosed intra-hour candle flicker
    last = ind.iloc[-2]
    prev = ind.iloc[-3]

    close = float(last["close"])
    ema20 = float(last["ema20"])
    ema50 = float(last["ema50"])
    atr14 = float(last["atr14"]) if pd.notna(last["atr14"]) else 0.0
    adx14 = float(last["adx14"]) if pd.notna(last["adx14"]) else 0.0
    rsi = float(last["rsi14"]) if pd.notna(last["rsi14"]) else 50.0
    h4_dir = _h4_bias(df_h4.iloc[:-1] if df_h4 is not None and len(df_h4) > 56 else df_h4)

    if atr14 <= 0:
        return {"signal": "HOLD", "confidence": 0.0, "atr14": 0.0, "adx14": round(adx14, 1), "rsi": round(rsi, 1), "reason": "Zero ATR14"}

    # Regime A: Primary Trend Continuation
    if adx14 >= eff_min_adx:
        if close > ema20 > ema50 and 52.0 <= rsi <= 72.0 and h4_dir in ("BULL", "NEUTRAL"):
            conf = round(min(0.95, 0.55 + (adx14 - eff_min_adx) * 0.015), 2)
            return {"signal": "BUY", "confidence": conf, "atr14": atr14, "adx14": round(adx14, 1), "rsi": round(rsi, 1), "reason": f"Trend BUY (ADX={adx14:.1f}, RSI={rsi:.1f}, H4={h4_dir})"}
        if close < ema20 < ema50 and 28.0 <= rsi <= 48.0 and h4_dir in ("BEAR", "NEUTRAL"):
            conf = round(min(0.95, 0.55 + (adx14 - eff_min_adx) * 0.015), 2)
            return {"signal": "SELL", "confidence": conf, "atr14": atr14, "adx14": round(adx14, 1), "rsi": round(rsi, 1), "reason": f"Trend SELL (ADX={adx14:.1f}, RSI={rsi:.1f}, H4={h4_dir})"}

    # Regime B: H4-Aligned EMA20 Pullback Re-Entry
    if adx14 >= max(16.0, eff_min_adx - 4.0):
        if h4_dir == "BULL" and ema20 > ema50 and float(prev["low"]) <= float(prev["ema20"]) and close > ema20 and 45.0 <= rsi <= 68.0:
            return {"signal": "BUY", "confidence": 0.62, "atr14": atr14, "adx14": round(adx14, 1), "rsi": round(rsi, 1), "reason": f"H4 Pullback BUY (ADX={adx14:.1f}, RSI={rsi:.1f})"}
        if h4_dir == "BEAR" and ema20 < ema50 and float(prev["high"]) >= float(prev["ema20"]) and close < ema20 and 32.0 <= rsi <= 55.0:
            return {"signal": "SELL", "confidence": 0.62, "atr14": atr14, "adx14": round(adx14, 1), "rsi": round(rsi, 1), "reason": f"H4 Pullback SELL (ADX={adx14:.1f}, RSI={rsi:.1f})"}

    return {
        "signal": "HOLD",
        "confidence": 0.0,
        "atr14": atr14,
        "adx14": round(adx14, 1),
        "rsi": round(rsi, 1),
        "reason": f"No setup (ADX={adx14:.1f}, RSI={rsi:.1f}, H4={h4_dir})",
    }
 
