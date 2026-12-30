import logging
import time
import pandas as pd
import MetaTrader5 as mt5

logger = logging.getLogger("FQRE_PLATFORM")

def connect_mt5_with_retry(cfg: dict, wait_seconds: int = 60) -> bool:
    acc_cfg = cfg["account"]
    login_id = int(acc_cfg["login"])
    pwd = cfg.get("mt5_password", "")
    srv = acc_cfg["server"]
    ok = mt5.initialize(
        path=acc_cfg["mt5_path"],
        login=login_id,
        password=pwd,
        server=srv,
        timeout=60000,
    ) if pwd else mt5.initialize()
    if not ok:
        logger.warning(f"mt5.initialize failed: {mt5.last_error()} | path={acc_cfg.get('mt5_path')} server={srv}")
        return False
    for attempt in range(wait_seconds):
        term = mt5.terminal_info()
        if term and term.connected and term.trade_allowed:
            logger.info(f"MT5 terminal connected to {srv} (login={login_id}) after {attempt + 1}s.")
            return True
        if pwd and attempt in (10, 25, 40):
            mt5.login(login=login_id, password=pwd, server=srv, timeout=30000)
        time.sleep(1)
    term = mt5.terminal_info()
    logger.warning(f"MT5 terminal status at timeout: term={term} last_error={mt5.last_error()}")
    return False

def fetch_ohlcv_bars(symbol: str, timeframe=mt5.TIMEFRAME_H1, count: int = 150) -> pd.DataFrame:
    mt5.symbol_select(symbol, True)
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, count)
    if rates is None or len(rates) < 60:
        return pd.DataFrame()
    df = pd.DataFrame(rates)
    df["time"] = pd.to_datetime(df["time"], unit="s", utc="True")
    return df