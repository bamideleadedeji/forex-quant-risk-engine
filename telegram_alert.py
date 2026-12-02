import os
import requests
from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def send_telegram_alert(message: str) -> None:
    """Sends instant push alerts to Telegram when orders fill or risk events trigger."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

    if not token or not chat_id:
        return

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": f"[FQRE v3.4 Quant Alert]\n\n{message}",
    }

    try:
        response = requests.post(url, json=payload, timeout=8)
        if response.status_code != 200:
            print(f"  [WARN] Telegram alert failed: {response.text}")
    except Exception as exc:
        print(f"  [WARN] Telegram connection error: {exc}")
