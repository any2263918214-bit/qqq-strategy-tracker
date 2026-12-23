import json
import os
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf

from strategy_engine import evaluate_strategy

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "frontend" / "public" / "data"
CONFIG_PATH = ROOT / "config" / "strategy.json"

def fetch_market():
    ticker = yf.Ticker("QQQ")
    df = ticker.history(period="3y", interval="1d", auto_adjust=True)
    if df.empty:
        raise RuntimeError("No QQQ daily data returned by Yahoo Finance.")
    df = df.dropna(subset=["Close"]).copy()
    df.index = pd.to_datetime(df.index).tz_localize(None)
    return df.sort_index()

def send_telegram(message):
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print("Telegram not configured; skipping notification.")
        return False
    response = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": chat_id, "text": message},
        timeout=20,
    )
    response.raise_for_status()
    return True

def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with CONFIG_PATH.open(encoding="utf-8") as f:
        strategy = json.load(f)
    df = fetch_market()
    market_rows = [{
        "date": date.strftime("%Y-%m-%d"),
        "open": round(float(row["Open"]), 4),
        "high": round(float(row["High"]), 4),
        "low": round(float(row["Low"]), 4),
        "close": round(float(row["Close"]), 4),
        "volume": int(row["Volume"]) if pd.notna(row["Volume"]) else 0,
    } for date, row in df.tail(260).iterrows()]
    evaluation = evaluate_strategy(df, strategy)
    latest = market_rows[-1]
    signal = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "symbol": "QQQ",
        "bar_date": latest["date"],
        "latest_close": latest["close"],
        "strategy_id": strategy["strategy_id"],
        "strategy_name": strategy["name"],
        **evaluation,
    }
    market_payload = {
        "symbol": "QQQ", "timeframe": "1d",
        "source": "Yahoo Finance via yfinance",
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "bars": market_rows,
    }
    (DATA_DIR / "market.json").write_text(json.dumps(market_payload, indent=2), encoding="utf-8")
    (DATA_DIR / "signals.json").write_text(json.dumps(signal, indent=2), encoding="utf-8")

    state_path = DATA_DIR / "notification_state.json"
    try:
        previous = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    except json.JSONDecodeError:
        previous = {}
    event = evaluation.get("last_event")
    is_new_event = bool(event and event.get("date") == signal["bar_date"] and event.get("type") in {"BUY", "SELL"})
    dedupe_key = f'{event.get("date")}:{event.get("type")}:{event.get("entry_type", "")}' if event else ""
    if is_new_event and previous.get("last_key") != dedupe_key:
        event_label = "BUY" if event["type"] == "BUY" else "SELL / EXIT"
        message = (
            f"QQQ Strategy Alert\n"
            f"Date: {event['date']}\n"
            f"Strategy: {strategy['name']}\n"
            f"Event: {event_label}\n"
            f"Entry type: {event.get('entry_type', 'Unified exit')}\n"
            f"Close: ${event['price']:.2f}\n"
            "Note: condition alert only; no order was placed."
        )
        if send_telegram(message):
            state_path.write_text(json.dumps({"last_key": dedupe_key}, indent=2), encoding="utf-8")
    print(json.dumps(signal, indent=2))

if __name__ == "__main__":
    main()
