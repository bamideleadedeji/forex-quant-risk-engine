import os
import yaml
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def load_platform_config() -> dict:
    cfg_path = os.path.join(BASE_DIR, "config", "config.yaml")
    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    acc = cfg.setdefault("account", {})
    env_login = (os.getenv("MT5_LOGIN") or os.getenv("EXNESS_MT5_LOGIN") or "").strip()
    env_server = (os.getenv("MT5_SERVER") or os.getenv("EXNESS_MT5_SERVER") or "").strip()
    env_path = (os.getenv("MT5_PATH") or "").strip()
    if env_login:
        acc["login"] = int(env_login)
    if env_server:
        acc["server"] = env_server
    if env_path:
        acc["mt5_path"] = env_path
    cfg["mt5_password"] = (os.getenv("MT5_PASSWORD") or os.getenv("EXNESS_MT5_PASSWORD") or "").strip()
    cfg["finnhub_api_key"] = os.getenv("FINNHUB_API_KEY", "").strip()
    cfg["base_dir"] = BASE_DIR
    return cfg