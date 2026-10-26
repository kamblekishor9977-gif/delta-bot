import os
import time
import json
import requests
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler

class SimpleHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"KK Signal System V2 (BTC, ETH, XAUT) is Active & Running!")
        
    def log_message(self, format, *args):
        return

def run_web_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(('0.0.0.0', port), SimpleHandler)
    server.serve_forever()

BASE_URL = "https://api.delta.exchange"

# Telegram Bot Credentials
TELEGRAM_BOT_TOKEN = "8895941463:AAF8I7ZgfDqcO8AlEdo_4JW8oup4JsnckPY"
TELEGRAM_CHAT_ID = "752964344"

STATE_FILE = "trade_state.json"

def load_state():
    coins = ["BTC-USDT", "ETH-USDT", "XAUTUSD"]
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                data = json.load(f)
                return data.get("pos", {c: 0 for c in coins}), data.get("sl", {c: None for c in coins}), data.get("entry", {c: None for c in coins})
        except:
            pass
    return {c: 0 for c in coins}, {c: None for c in coins}, {c: None for c in coins}

def save_state(pos, sl, entry):
    try:
        with open(STATE_FILE, "w") as f:
            json.dump({"pos": pos, "sl": sl, "entry": entry}, f)
    except Exception as e:
        print(f"⚠️ State Save Error: {e}", flush=True)

def send_telegram_message(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message,
        "parse_mode": "HTML"
    }
    for attempt in range(3):
        try:
            res = requests.post(url, json=payload, timeout=15)
            if res.status_code == 200:
                break
        except Exception as e:
            print(f"⚠️ Telegram Alert Retry ({attempt+1}/3): {e}", flush=True)
            time.sleep(2)

def fetch_market_data():
    timestamp = int(time.time())
    url = f"{BASE_URL}/v2/tickers?t={timestamp}"
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json", "Cache-Control": "no-cache"}
    market_data = {}
    try:
        res = requests.get(url, headers=headers, timeout=10)
        if res.status_code == 200:
            data = res.json()
            if data.get("success") and data.get("result"):
                for ticker in data["result"]:
                    sym = ticker.get("symbol") or ticker.get("contract_symbol", "")
                    c_type = ticker.get("contract_type", "")
                    
                    if c_type == "perpetual" or sym in ["BTCUSDT", "ETHUSDT", "BTC-USDT", "ETH-USDT", "XAUTUSD"]:
                        close_price = ticker.get("close") or ticker.get("mark_price") or ticker.get("ltp")
                        high_price = ticker.get("high_24h") or ticker.get("mark_high_24h") or close_price
                        low_price = ticker.get("low_24h") or ticker.get("mark_low_24h") or close_price
                        open_price = ticker.get("open_24h") or close_price

                        if close_price:
                            c_val = float(close_price)
                            h_val = float(high_price) if high_price else c_val
                            l_val = float(low_price) if low_price else c_val
                            o_val = float(open_price) if open_price else c_val

                            candle_info = {
                                "close": c_val,
                                "high": h_val,
                                "low": l_val,
                                "open": o_val
                            }

                            if ("BTC" in sym) and c_val > 10000:
                                market_data["BTC-USDT"] = candle_info
                            elif ("ETH" in sym) and c_val > 500:
                                market_data["ETH-USDT"] = candle_info
                            elif ("XAUT" in sym) and c_val > 1000:
                                market_data["XAUTUSD"] = candle_info
    except Exception as e:
        print(f"⚠️ Live Fetch Exception: {e}", flush=True)
    return market_data

def calculate_pivots(high_d, low_d, close_d):
    # Standard Pivots
    p_std  = (high_d + low_d + close_d) / 3.0
    r1_std = (2 * p_std) - low_d
    s1_std = (2 * p_std) - high_d
    r2_std = p_std + (high_d - low_d)
    s2_std = p_std - (high_d - low_d)
    r3_std = high_d + 2 * (p_std - low_d)
    s3_std = high_d - 2 * (high_d - low_d)

    # Fibonacci Pivots
    rng = high_d - low_d
    p_fib  = p_std
    r1_fib = p_fib + (rng * 0.382)
    r2_fib = p_fib + (rng * 0.618)
    r3_fib = p_fib + (rng * 1.000)
    s1_fib = p_fib - (rng * 0.382)
    s2_fib = p_fib - (rng * 0.618)
    s3_fib = p_fib - (rng * 1.000)

    return {
        "supports": [s1_fib, s2_fib, s3_fib, s1_std, s2_std, s3_std],
        "resistances": [r1_fib, r2_fib, r3_fib, r1_std, r2_std, r3_std],
        "p_std": p_std,
        "high": high_d,
        "low": low_d
    }

def run_kk_signal_system():
    print("🚀 KK Signal System V2 (Exact PineScript Logic) - Live Engine Active!", flush=True)
    send_telegram_message("🚀 <b>KK Signal System V2</b> Live Engine Started with PineScript Indicator Logic!")
    
    pos, sl, entry_price = load_state()

    while True:
        try:
            m_data = fetch_market_data()
            
            if m_data:
                for active_sym, c_data in m_data.items():
                    c_close = c_data["close"]
                    c_high  = c_data["high"]
                    c_low   = c_data["low"]
                    c_open  = c_data["open"]

                    is_green = c_close > c_open
                    is_red   = c_close < c_open

                    pivots = calculate_pivots(c_high, c_low, c_close)

                    # Check for Crossover on Supports or Crossunder on Resistances
                    crossover_support = any(c_close >= s for s in pivots["supports"])
                    crossunder_resist = any(c_close <= r for r in pivots["resistances"])

                    raw_buy  = is_green and crossover_support
                    raw_sell = is_red and crossunder_resist

                    current_pos = pos.get(active_sym, 0)
                    current_sl  = sl.get(active_sym, None)
                    current_entry = entry_price.get(active_sym, None)

                    # Position Tracking & Signal Generation
                    if current_pos == 0:
                        if raw_buy:
                            pos[active_sym] = 1
                            sl[active_sym] = round(c_low, 2)       # SL set to Candle Low
                            entry_price[active_sym] = round(c_close, 2) # Entry set to Candle Close
                            
                            entry = entry_price[active_sym]
                            risk = abs(entry - sl[active_sym])

                            t1 = round(entry + (1.0 * risk), 2)
                            t2 = round(entry + (2.0 * risk), 2)
                            t3 = round(entry + (3.0 * risk), 2)
                            t4 = round(entry + (4.0 * risk), 2)
                            t5 = round(entry + (5.0 * risk), 2)

                            save_state(pos, sl, entry_price)

                            msg = (
                                f"🟢 <b>BUY SIGNAL GENERATED!</b>\n"
                                f"Symbol: <b>{active_sym}</b>\n"
                                f"Status: <b>LONG</b>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"📍 <b>Entry Price:</b> <code>{entry}</code>\n"
                                f"🛑 <b>Stop Loss (Low):</b> <code>{sl[active_sym]}</code>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"🎯 <b>Target 1:1</b> ➜ <code>{t1}</code>\n"
                                f"🎯 <b>Target 1:2</b> ➜ <code>{t2}</code>\n"
                                f"🎯 <b>Target 1:3</b> ➜ <code>{t3}</code>\n"
                                f"🎯 <b>Target 1:4</b> ➜ <code>{t4}</code>\n"
                                f"🎯 <b>Target 1:5</b> ➜ <code>{t5}</code>"
                            )
                            print(f"BUY Signal generated for {active_sym} at Price: {entry}", flush=True)
                            send_telegram_message(msg)

                        elif raw_sell:
                            pos[active_sym] = -1
                            sl[active_sym] = round(c_high, 2)      # SL set to Candle High
                            entry_price[active_sym] = round(c_close, 2) # Entry set to Candle Close
                            
                            entry = entry_price[active_sym]
                            risk = abs(entry - sl[active_sym])

                            t1 = round(entry - (1.0 * risk), 2)
                            t2 = round(entry - (2.0 * risk), 2)
                            t3 = round(entry - (3.0 * risk), 2)
                            t4 = round(entry - (4.0 * risk), 2)
                            t5 = round(entry - (5.0 * risk), 2)

                            save_state(pos, sl, entry_price)

                            msg = (
                                f"🔴 <b>SELL SIGNAL GENERATED!</b>\n"
                                f"Symbol: <b>{active_sym}</b>\n"
                                f"Status: <b>SHORT</b>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"📍 <b>Entry Price:</b> <code>{entry}</code>\n"
                                f"🛑 <b>Stop Loss (High):</b> <code>{sl[active_sym]}</code>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"🎯 <b>Target 1:1</b> ➜ <code>{t1}</code>\n"
                                f"🎯 <b>Target 1:2</b> ➜ <code>{t2}</code>\n"
                                f"🎯 <b>Target 1:3</b> ➜ <code>{t3}</code>\n"
                                f"🎯 <b>Target 1:4</b> ➜ <code>{t4}</code>\n"
                                f"🎯 <b>Target 1:5</b> ➜ <code>{t5}</code>"
                            )
                            print(f"SELL Signal generated for {active_sym} at Price: {entry}", flush=True)
                            send_telegram_message(msg)
                    
                    # Stop Loss Tracking Logic
                    elif current_pos == 1 and current_sl is not None and c_low <= current_sl:
                        msg = f"❌ <b>STOP LOSS HIT (LONG)!</b>\nSymbol: {active_sym}\nPrice: <code>{c_close}</code>"
                        print(f"SL Hit for {active_sym} at Price: {c_close}", flush=True)
                        send_telegram_message(msg)
                        pos[active_sym], sl[active_sym], entry_price[active_sym] = 0, None, None
                        save_state(pos, sl, entry_price)

                    elif current_pos == -1 and current_sl is not None and c_high >= current_sl:
                        msg = f"❌ <b>STOP LOSS HIT (SHORT)!</b>\nSymbol: {active_sym}\nPrice: <code>{c_close}</code>"
                        print(f"SL Hit for {active_sym} at Price: {c_close}", flush=True)
                        send_telegram_message(msg)
                        pos[active_sym], sl[active_sym], entry_price[active_sym] = 0, None, None
                        save_state(pos, sl, entry_price)

                    status = "LONG" if pos[active_sym] == 1 else ("SHORT" if pos[active_sym] == -1 else "NEUTRAL")
                    print(f"[1-Min Scan] Symbol: {active_sym} | Price: {c_close} | Status: {status}", flush=True)
            else:
                print("⚠️ Waiting for live prices...", flush=True)

            print("----------------------------------------", flush=True)
            
            sleep_time = 60 - (time.time() % 60)
            time.sleep(sleep_time)

        except Exception as e:
            print(f"⚠️ Main Loop Critical Error: {e}", flush=True)
            time.sleep(10)

if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    run_kk_signal_system()
                        
