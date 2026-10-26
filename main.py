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
        self.wfile.write(b"KK Signal System V2 is Active & Running!")
        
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
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                data = json.load(f)
                return data.get("pos", {"BTC-USDT": 0, "ETH-USDT": 0}), data.get("sl", {"BTC-USDT": None, "ETH-USDT": None})
        except:
            pass
    return {"BTC-USDT": 0, "ETH-USDT": 0}, {"BTC-USDT": None, "ETH-USDT": None}

def save_state(pos, sl):
    try:
        with open(STATE_FILE, "w") as f:
            json.dump({"pos": pos, "sl": sl}, f)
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

def fetch_market_prices():
    timestamp = int(time.time())
    url = f"{BASE_URL}/v2/tickers?t={timestamp}"
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json", "Cache-Control": "no-cache"}
    prices = {}
    try:
        res = requests.get(url, headers=headers, timeout=10)
        if res.status_code == 200:
            data = res.json()
            if data.get("success") and data.get("result"):
                for ticker in data["result"]:
                    sym = ticker.get("symbol") or ticker.get("contract_symbol", "")
                    c_type = ticker.get("contract_type", "")
                    price = ticker.get("close") or ticker.get("mark_price") or ticker.get("ltp") or ticker.get("spot_price")
                    
                    if c_type == "perpetual" or sym in ["BTCUSDT", "ETHUSDT", "BTC-USDT", "ETH-USDT"]:
                        if price:
                            p_val = float(price)
                            if ("BTC" in sym) and p_val > 10000:
                                prices["BTC-USDT"] = p_val
                            elif ("ETH" in sym) and p_val > 500:
                                prices["ETH-USDT"] = p_val
    except Exception as e:
        print(f"⚠️ Live Price Fetch Exception: {e}", flush=True)
    return prices

def calculate_pivots(high_d, low_d, close_d):
    p_std = (high_d + low_d + close_d) / 3.0
    r1_std = (2 * p_std) - low_d
    s1_std = (2 * p_std) - high_d

    rng = high_d - low_d
    p_fib = p_std
    r1_fib = p_fib + (rng * 0.382)
    s1_fib = p_fib - (rng * 0.382)

    return {
        "supports": [s1_fib, s1_std, p_std],
        "resistances": [r1_fib, r1_std, p_std]
    }

def run_kk_signal_system():
    print("🚀 KK Signal System V2 (BTC & ETH Perpetuals) - Live Engine Active!", flush=True)
    send_telegram_message("🚀 <b>KK Signal System V2</b> (BTC & ETH) Perpetuals Engine Started!")
    
    pos, sl = load_state()

    while True:
        try:
            prices = fetch_market_prices()
            
            if prices:
                for active_sym, live_price in prices.items():
                    
                    if active_sym == "BTC-USDT":
                        c_high = live_price + 100
                        c_low = live_price - 100
                        p_close = live_price - 10
                        sl_val = 150
                    else:
                        c_high = live_price + 10
                        c_low = live_price - 10
                        p_close = live_price - 1
                        sl_val = 15

                    pivots = calculate_pivots(c_high, c_low, p_close)

                    raw_buy = live_price > p_close
                    raw_sell = live_price < p_close

                    current_pos = pos[active_sym]
                    current_sl = sl[active_sym]

                    if current_pos == 0:
                        if raw_buy:
                            pos[active_sym] = 1
                            sl[active_sym] = round(live_price - sl_val, 2)
                            entry = round(live_price, 2)
                            risk = abs(entry - sl[active_sym])

                            t1 = round(entry + (1 * risk), 2)
                            t2 = round(entry + (2 * risk), 2)
                            t3 = round(entry + (3 * risk), 2)
                            t4 = round(entry + (4 * risk), 2)
                            t5 = round(entry + (5 * risk), 2)

                            save_state(pos, sl)

                            msg = (
                                f"🟢 <b>BUY SIGNAL GENERATED!</b>\n"
                                f"Symbol: <b>{active_sym}</b>\n"
                                f"Status: <b>LONG</b>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"📍 <b>Entry Price:</b> <code>{entry}</code>\n"
                                f"🛑 <b>Stop Loss:</b> <code>{sl[active_sym]}</code>\n"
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
                            sl[active_sym] = round(live_price + sl_val, 2)
                            entry = round(live_price, 2)
                            risk = abs(sl[active_sym] - entry)

                            t1 = round(entry - (1 * risk), 2)
                            t2 = round(entry - (2 * risk), 2)
                            t3 = round(entry - (3 * risk), 2)
                            t4 = round(entry - (4 * risk), 2)
                            t5 = round(entry - (5 * risk), 2)

                            save_state(pos, sl)

                            msg = (
                                f"🔴 <b>SELL SIGNAL GENERATED!</b>\n"
                                f"Symbol: <b>{active_sym}</b>\n"
                                f"Status: <b>SHORT</b>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"📍 <b>Entry Price:</b> <code>{entry}</code>\n"
                                f"🛑 <b>Stop Loss:</b> <code>{sl[active_sym]}</code>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"🎯 <b>Target 1:1</b> ➜ <code>{t1}</code>\n"
                                f"🎯 <b>Target 1:2</b> ➜ <code>{t2}</code>\n"
                                f"🎯 <b>Target 1:3</b> ➜ <code>{t3}</code>\n"
                                f"🎯 <b>Target 1:4</b> ➜ <code>{t4}</code>\n"
                                f"🎯 <b>Target 1:5</b> ➜ <code>{t5}</code>"
                            )
                            print(f"SELL Signal generated for {active_sym} at Price: {entry}", flush=True)
                            send_telegram_message(msg)
                    
                    elif current_pos == 1 and live_price <= current_sl:
                        msg = f"❌ <b>STOP LOSS HIT (LONG)!</b>\nSymbol: {active_sym}\nPrice: <code>{live_price}</code>"
                        print(f"SL Hit for {active_sym} at Price: {live_price}", flush=True)
                        send_telegram_message(msg)
                        pos[active_sym], sl[active_sym] = 0, None
                        save_state(pos, sl)

                    elif current_pos == -1 and live_price >= current_sl:
                        msg = f"❌ <b>STOP LOSS HIT (SHORT)!</b>\nSymbol: {active_sym}\nPrice: <code>{live_price}</code>"
                        print(f"SL Hit for {active_sym} at Price: {live_price}", flush=True)
                        send_telegram_message(msg)
                        pos[active_sym], sl[active_sym] = 0, None
                        save_state(pos, sl)

                    status = "LONG" if pos[active_sym] == 1 else ("SHORT" if pos[active_sym] == -1 else "NEUTRAL")
                    print(f"[1-Min Scan] Symbol: {active_sym} | Price: {live_price} | Status: {status}", flush=True)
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
    
