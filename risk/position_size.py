import math


def compute_adaptive_risk_pct(
    base_risk_pct: float,
    equity: float,
    balance: float,
    peak_watermark: float = 10000.0,
    open_positions: list | None = None,
    same_dir_usd_count: int = 0,
    max_dd_pct: float = 0.08,
) -> tuple[float, float, float, str]:
    """
    Conservatively scales per-trade risk down during drawdown and correlated exposure.
    Never scales above 1.00x baseline risk.
    """
    capped_base = min(max(float(base_risk_pct), 0.0), 0.0030)
    hwm = max(float(peak_watermark), float(balance), float(equity), 1.0)
    dd_pct = max(0.0, (hwm - float(equity)) / hwm)

    if dd_pct >= float(max_dd_pct):
        dd_mult = 0.0
    elif dd_pct >= 0.05:
        dd_mult = 0.35
    elif dd_pct >= 0.025:
        dd_mult = 0.50
    elif dd_pct >= 0.01:
        dd_mult = 0.75
    else:
        dd_mult = 1.00

    open_count = len(open_positions) if open_positions else 0
    if same_dir_usd_count >= 1:
        corr_mult = 0.80
    elif open_count >= 2:
        corr_mult = 0.90
    else:
        corr_mult = 1.00

    combined_mult = round(dd_mult * corr_mult, 4)
    eff_risk = round(capped_base * combined_mult, 6)
    note = f"AdaptiveRisk={eff_risk*100:.3f}% (DD={dd_pct*100:.2f}% x{dd_mult:.2f}, Corr x{corr_mult:.2f})"
    return eff_risk, dd_pct, combined_mult, note


def compute_dynamic_lot_size(
    equity: float,
    sl_distance: float,
    tick_size: float,
    tick_value: float,
    risk_pct: float,
    vol_min: float = 0.01,
    vol_max: float = 10.0,
    vol_step: float = 0.01,
) -> float:
    if equity <= 0 or sl_distance <= 0 or tick_size <= 0 or tick_value <= 0 or risk_pct <= 0:
        return vol_min
    risk_dollars = equity * risk_pct
    loss_per_lot = (sl_distance / tick_size) * tick_value
    raw_lots = risk_dollars / max(loss_per_lot, 1e-6)
    stepped = math.floor(raw_lots / vol_step) * vol_step
    return round(max(vol_min, min(vol_max, stepped)), 2)
