from datetime import datetime, timezone


def _usd_direction(symbol: str, side: str) -> int:
    sym = symbol.upper()
    is_buy = str(side).upper() in ("BUY", "0")
    if sym.startswith("USD"):
        return 1 if is_buy else -1
    if "USD" in sym:
        return -1 if is_buy else 1
    return 0


def evaluate_risk_gate(
    symbol: str, signal: str, spread_pips: float, equity: float, balance: float,
    free_margin: float, open_positions: list, risk_cfg: dict, news_ok: bool,
    news_reason: str, now_utc: datetime | None = None,
    peak_equity: float | None = None, daily_start_equity: float | None = None,
) -> tuple[bool, list[str]]:
    trail = []
    now_utc = now_utc or datetime.now(timezone.utc)
    fri_cutoff = int(risk_cfg.get("friday_cutoff_hour_utc", 15))
    if now_utc.weekday() in (5, 6) or (now_utc.weekday() == 4 and now_utc.hour >= fri_cutoff):
        trail.append(f"Weekend/Friday Cutoff Filter = BLOCKED (Fri >={fri_cutoff:02d}:00 UTC)")
        return False, trail
    if not (7 <= now_utc.hour < 20):
        trail.append(f"Session Window Filter = BLOCKED ({now_utc.hour:02d}:00 UTC)")
        return False, trail
    trail.append(f"Session/Weekend Filter = PASS ({now_utc.hour:02d}:00 UTC)")
    if not news_ok:
        trail.append(f"News Filter = {news_reason}")
        return False, trail
    trail.append("News Filter = PASS")

    is_cross = "USD" not in symbol.upper()
    max_spread = float(risk_cfg.get("max_cross_spread_pips", 3.5)) if is_cross else float(risk_cfg.get("max_spread_pips", 2.2))
    if spread_pips > max_spread:
        trail.append(f"Spread Filter = BLOCKED ({spread_pips:.1f}p > {max_spread}p)")
        return False, trail
    trail.append(f"Spread Filter = PASS ({spread_pips:.1f}p <= {max_spread}p)")

    peak_ref = max(float(peak_equity or 0.0), float(balance), float(equity), 1.0)
    dd_pct = max(0.0, (peak_ref - float(equity)) / peak_ref)
    max_dd = float(risk_cfg.get("max_drawdown_pct", 0.08))
    if dd_pct >= max_dd:
        trail.append(f"Drawdown Circuit Breaker = TRIPPED ({dd_pct*100:.2f}% >= {max_dd*100:.1f}%)")
        return False, trail

    if daily_start_equity and daily_start_equity > 0:
        daily_dd = max(0.0, (float(daily_start_equity) - float(equity)) / float(daily_start_equity))
        max_daily = float(risk_cfg.get("max_daily_loss_pct", 0.02))
        if daily_dd >= max_daily:
            trail.append(f"Daily Loss Guard = TRIPPED ({daily_dd*100:.2f}% >= {max_daily*100:.1f}%)")
            return False, trail
    trail.append(f"Drawdown Guard = PASS (HWM DD {dd_pct*100:.2f}%)")

    open_syms = {getattr(p, "symbol", "") for p in open_positions}
    max_pos = int(risk_cfg.get("max_open_positions", 4))
    if symbol in open_syms or len(open_positions) >= max_pos:
        trail.append(f"Portfolio Cap = BLOCKED (Open: {len(open_positions)}/{max_pos})")
        return False, trail
    trail.append(f"Portfolio Cap = PASS ({len(open_positions)}/{max_pos})")

    new_dir = _usd_direction(symbol, signal)
    same_dir = sum(1 for p in open_positions if new_dir != 0 and _usd_direction(getattr(p, "symbol", ""), "BUY" if getattr(p, "type", 0) == 0 else "SELL") == new_dir)
    max_same = int(risk_cfg.get("max_usd_exposure", 2))
    if new_dir != 0 and same_dir >= max_same:
        trail.append(f"Correlation Guard = BLOCKED (Same-Dir USD {same_dir}/{max_same})")
        return False, trail
    trail.append(f"Correlation Guard = PASS (Same-Dir USD {same_dir}/{max_same})")

    if free_margin < equity * 0.20:
        trail.append("Margin Guard = BLOCKED (Insufficient free margin)")
        return False, trail
    trail.append("Margin Guard = PASS")
    return True, trail
 
