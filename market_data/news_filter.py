from datetime import datetime, timezone, timedelta
import json
import os
import requests

CACHE_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "news_cache.json")
FF_CALENDAR_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"


def _load_ff_events(ttl_minutes: int = 60) -> list[dict]:
    now_utc = datetime.now(timezone.utc)
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as cf:
                cached = json.load(cf)
            fetched_at = datetime.fromisoformat(cached.get("fetched_utc", ""))
            if (now_utc - fetched_at).total_seconds() < ttl_minutes * 60:
                return cached.get("events", [])
        except Exception:
            pass

    resp = requests.get(FF_CALENDAR_URL, timeout=10, headers={"User-Agent": "FQRE-Quant-Engine/3.4"})
    resp.raise_for_status()
    events = resp.json()
    if isinstance(events, list):
        with open(CACHE_FILE, "w", encoding="utf-8") as cf:
            json.dump({"fetched_utc": now_utc.isoformat(), "events": events}, cf)
        return events
    return []


def check_high_impact_news(symbol: str, api_key: str, blackout_minutes: int = 60) -> tuple[bool, str]:
    currencies = {symbol[:3].upper(), symbol[3:6].upper()}
    now_utc = datetime.now(timezone.utc)
    start_str = (now_utc - timedelta(minutes=blackout_minutes)).strftime("%Y-%m-%d")
    end_str = (now_utc + timedelta(minutes=blackout_minutes)).strftime("%Y-%m-%d")

    # 1. Primary: Finnhub Economic Calendar (if valid paid API key is configured)
    if api_key:
        try:
            url = f"https://finnhub.io/api/v1/calendar/economic?from={start_str}&to={end_str}&token={api_key}"
            resp = requests.get(url, timeout=8)
            if resp.status_code == 200:
                events = resp.json().get("economicCalendar", [])
                for ev in events:
                    if str(ev.get("impact", "")).lower() != "high":
                        continue
                    country = str(ev.get("country", "")).upper()
                    if any(c[:2] in country for c in currencies):
                        ev_time = datetime.fromisoformat(str(ev.get("time", "")).replace("Z", "+00:00"))
                        if abs((ev_time - now_utc).total_seconds()) <= blackout_minutes * 60:
                            return False, f"BLOCKED: High-impact news ({ev.get('event')})"
                return True, "PASS (Finnhub)"
        except Exception:
            pass

    # 2. Fallback: Cached Forex Factory Weekly JSON Feed (60-min TTL avoids rate limits)
    try:
        ff_events = _load_ff_events(ttl_minutes=60)
        for ev in ff_events:
            if str(ev.get("impact", "")).lower() != "high":
                continue
            ccy = str(ev.get("country", "")).upper().strip()
            if ccy in currencies:
                ev_time = datetime.fromisoformat(str(ev.get("date", "")).replace("Z", "+00:00")).astimezone(timezone.utc)
                if abs((ev_time - now_utc).total_seconds()) <= blackout_minutes * 60:
                    return False, f"BLOCKED: High-impact {ccy} news ({ev.get('title')})"
        return True, "PASS (FF Calendar)"
    except Exception:
        return True, "PASS (Calendar feed unreachable)"
