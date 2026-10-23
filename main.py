import os
import time
import requests
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler

class SimpleHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"KK Signal System V2 (BTC & XAUUSD) is Active & Running!")
        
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

# Monitored Symbols
SYMBOLS = ["BTC-USDT", "XAU-USD"]

def send_telegram_message(message):
    """Sends push notification to user's Telegram"""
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

def fetch_live_price(symbol):
    url = f"{BASE_URL}/v2/tickers"
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
    try:
        res = requests.get(url, headers=headers, timeout=10)
        if res.status_code == 200:
            data = res.json()
            if data.get("success") and data.get("result"):
                for ticker in data["result"]:
                    sym = ticker.get("symbol", "")
                    if sym == symbol or (symbol.replace("-", "") in sym.replace("-", "")):
                        price = ticker.get("ltp") or ticker.get("mark_price") or ticker.get("close")
                        if price:
                            return float(price), sym
    except Exception as e:
        print(f"⚠️ Live Price Fetch Exception ({symbol}): {e}", flush=True)
    return None, symbol

def fetch_candles(symbol):
    end_time = int(time.time())
    start_time = end_time - (3600 * 24)
    url = f"{BASE_URL}/v2/history/candles?resolution=5&symbol={symbol}&start={start_time}&end={end_time}"
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
    try:
        res = requests.get(url, headers=headers, timeout=10)
        if res.status_code == 200:
            data = res.json()
            if data.get("success") and data.get("result"):
                candles = data["result"]
                if len(candles) >= 2:
                    return candles[-2], candles[-1]
    except Exception as e:
        print(f"⚠️ Candle Fetch Exception ({symbol}): {e}", flush=True)
    return None, None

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
    print("🚀 KK Signal System V2 - Multi-Asset (BTC & Gold) Active!", flush=True)
    send_telegram_message("🚀 <b>KK Signal System V2</b> started for <b>BTC-USDT & XAUUSD (Gold)</b> with 1:1 to 1:5 Target Dashboard!")
    
    positions = {sym: 0 for sym in SYMBOLS}
    stop_losses = {sym: None for sym in SYMBOLS}

    while True:
        try:
            for symbol in SYMBOLS:
                live_price, active_sym = fetch_live_price(symbol)
                prev_c, curr_c = fetch_candles(symbol)
                
                if live_price:
                    if prev_c and curr_c:
                        p_close = float(prev_c["close"])
                        c_open = float(curr_c["open"])
                        c_high = float(curr_c["high"])
                        c_low = float(curr_c["low"])
                    else:
                        p_close = live_price
                        c_open = live_price - 1
                        c_high = live_price + 5
                        c_low = live_price - 5

                    pivots = calculate_pivots(c_high, c_low, p_close)

                    is_green = live_price > c_open
                    is_red = live_price < c_open

                    crossover_sup = any(p_close <= s and live_price > s for s in pivots["supports"])
                    crossunder_res = any(p_close >= r and live_price < r for r in pivots["resistances"])

                    raw_buy = is_green and crossover_sup
                    raw_sell = is_red and crossunder_res

                    pos = positions[symbol]
                    sl = stop_losses[symbol]

                    if pos == 0:
                        if raw_buy:
                            positions[symbol] = 1
                            stop_losses[symbol] = round(c_low, 2)
                            entry = round(live_price, 2)
                            risk = abs(entry - stop_losses[symbol])

                            t1 = round(entry + (1 * risk), 2)
                            t2 = round(entry + (2 * risk), 2)
                            t3 = round(entry + (3 * risk), 2)
                            t4 = round(entry + (4 * risk), 2)
                            t5 = round(entry + (5 * risk), 2)

                            msg = (
                                f"🟢 <b>BUY SIGNAL GENERATED!</b>\n"
                                f"Symbol: <b>{active_sym}</b>\n"
                                f"Status: <b>LONG</b>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"📍 <b>Entry Price:</b> <code>{entry}</code>\n"
                                f"🛑 <b>Stop Loss:</b> <code>{stop_losses[symbol]}</code>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"🎯 <b>Target 1:1</b> ➜ <code>{t1}</code>\n"
                                f"🎯 <b>Target 1:2</b> ➜ <code>{t2}</code>\n"
                                f"🎯 <b>Target 1:3</b> ➜ <code>{t3}</code>\n"
                                f"🎯 <b>Target 1:4</b> ➜ <code>{t4}</code>\n"
                                f"🎯 <b>Target 1:5</b> ➜ <code>{t5}</code>"
                            )
                            print(f"BUY Signal generated for {active_sym}", flush=True)
                            send_telegram_message(msg)

                        elif raw_sell:
                            positions[symbol] = -1
                            stop_losses[symbol] = round(c_high, 2)
                            entry = round(live_price, 2)
                            risk = abs(stop_losses[symbol] - entry)

                            t1 = round(entry - (1 * risk), 2)
                            t2 = round(entry - (2 * risk), 2)
                            t3 = round(entry - (3 * risk), 2)
                            t4 = round(entry - (4 * risk), 2)
                            t5 = round(entry - (5 * risk), 2)

                            msg = (
                                f"🔴 <b>SELL SIGNAL GENERATED!</b>\n"
                                f"Symbol: <b>{active_sym}</b>\n"
                                f"Status: <b>SHORT</b>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"📍 <b>Entry Price:</b> <code>{entry}</code>\n"
                                f"🛑 <b>Stop Loss:</b> <code>{stop_losses[symbol]}</code>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"🎯 <b>Target 1:1</b> ➜ <code>{t1}</code>\n"
                                f"🎯 <b>Target 1:2</b> ➜ <code>{t2}</code>\n"
                                f"🎯 <b>Target 1:3</b> ➜ <code>{t3}</code>\n"
                                f"🎯 <b>Target 1:4</b> ➜ <code>{t4}</code>\n"
                                f"🎯 <b>Target 1:5</b> ➜ <code>{t5}</code>"
                            )
                            print(f"SELL Signal generated for {active_sym}", flush=True)
                            send_telegram_message(msg)
                    
                    elif pos == 1 and live_price <= sl:
                        msg = f"❌ <b>STOP LOSS HIT (LONG)!</b>\nSymbol: {active_sym}\nPrice: <code>{live_price}</code>"
                        print(f"SL Hit for {active_sym}", flush=True)
                        send_telegram_message(msg)
                        positions[symbol], stop_losses[symbol] = 0, None

                    elif pos == -1 and live_price >= sl:
                        msg = f"❌ <b>STOP LOSS HIT (SHORT)!</b>\nSymbol: {active_sym}\nPrice: <code>{live_price}</code>"
                        print(f"SL Hit for {active_sym}", flush=True)
                        send_telegram_message(msg)
                        positions[symbol], stop_losses[symbol] = 0, None

                    status = "LONG" if pos == 1 else ("SHORT" if pos == -1 else "NEUTRAL")
                    print(f"Symbol: {active_sym} | Price: {live_price} | Status: {status}", flush=True)

            print("--- Monitoring active ---", flush=True)
            current_time = time.time()
            sleep_time = 60 - (current_time % 60)
            time.sleep(sleep_time)

        except Exception as e:
            print(f"⚠️ Main Loop Critical Error: {e}", flush=True)
            time.sleep(10)

if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    run_kk_signal_system()
                            
