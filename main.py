import os
import time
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

def fetch_live_price():
    timestamp = int(time.time())
    url = f"{BASE_URL}/v2/tickers?t={timestamp}"
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json", "Cache-Control": "no-cache"}
    try:
        res = requests.get(url, headers=headers, timeout=10)
        if res.status_code == 200:
            data = res.json()
            if data.get("success") and data.get("result"):
                for ticker in data["result"]:
                    sym = ticker.get("symbol", "")
                    if sym in ["BTC-USDT", "BTC_USDT", "BTCUSD"] or ("BTC" in sym and "USDT" in sym):
                        price = ticker.get("ltp") or ticker.get("mark_price") or ticker.get("close")
                        if price and float(price) > 50000:
                            return float(price), sym
    except Exception as e:
        print(f"⚠️ Live Price Fetch Exception: {e}", flush=True)
    return None, "BTC-USDT"

def fetch_closed_candle_data(symbol="BTC-USDT"):
    """Fetch exact latest CLOSED 5m candle OHLC data from Delta Exchange"""
    url = f"{BASE_URL}/v2/history/candles?resolution=5m&symbol={symbol}"
    try:
        res = requests.get(url, timeout=10)
        if res.status_code == 200:
            data = res.json()
            result = data.get("result", [])
            if data.get("success") and len(result) > 0:
                closed_candle = result[0]
                high = float(closed_candle["h"])
                low = float(closed_candle["l"])
                close = float(closed_candle["c"])
                open_p = float(closed_candle["o"])
                return high, low, close, open_p
    except Exception as e:
        print(f"⚠️ Candle Fetch Exception: {e}", flush=True)
    return None, None, None, None

def calculate_pivots(high_d, low_d, close_d):
    # Standard Pivots (PP, R1, R2, R3, S1, S2, S3)
    p_std = (high_d + low_d + close_d) / 3.0
    r1_std = (2 * p_std) - low_d
    s1_std = (2 * p_std) - high_d
    r2_std = p_std + (high_d - low_d)
    s2_std = p_std - (high_d - low_d)
    r3_std = high_d + 2 * (p_std - low_d)
    s3_std = low_d - 2 * (high_d - p_std)

    # Fibonacci Pivots (PP, R1, R2, R3, S1, S2, S3)
    rng = high_d - low_d
    p_fib = p_std
    r1_fib = p_fib + (rng * 0.382)
    s1_fib = p_fib - (rng * 0.382)
    r2_fib = p_fib + (rng * 0.618)
    s2_fib = p_fib - (rng * 0.618)
    r3_fib = p_fib + (rng * 1.000)
    s3_fib = p_fib - (rng * 1.000)

    return {
        "std": {
            "pp": p_std,
            "supports": [s1_std, s2_std, s3_std],
            "resistances": [r1_std, r2_std, r3_std]
        },
        "fib": {
            "pp": p_fib,
            "supports": [s1_fib, s2_fib, s3_fib],
            "resistances": [r1_fib, r2_fib, r3_fib]
        }
    }

def run_kk_signal_system():
    print("🚀 KK Signal System V2 - Full Pivots (Std & Fib) Engine Active!", flush=True)
    send_telegram_message("🚀 <b>KK Signal System V2</b> started with Full Standard & Fibonacci R1-R3 / S1-S3 Levels!")
    
    pos = 0  
    sl = None
    last_processed_candle_time = None

    while True:
        try:
            live_price, active_sym = fetch_live_price()
            current_time = time.time()
            
            # Check Stop Loss live on every 1-min interval if position is open
            if pos == 1 and live_price and live_price <= sl:
                msg = f"❌ <b>STOP LOSS HIT (LONG)!</b>\nSymbol: {active_sym}\nPrice: <code>{live_price}</code>"
                print(f"SL Hit at Price: {live_price}", flush=True)
                send_telegram_message(msg)
                pos, sl = 0, None

            elif pos == -1 and live_price and live_price >= sl:
                msg = f"❌ <b>STOP LOSS HIT (SHORT)!</b>\nSymbol: {active_sym}\nPrice: <code>{live_price}</code>"
                print(f"SL Hit at Price: {live_price}", flush=True)
                send_telegram_message(msg)
                pos, sl = 0, None

            current_5m_timestamp = int(current_time // 300) * 300

            if last_processed_candle_time != current_5m_timestamp:
                c_high, c_low, p_close, p_open = fetch_closed_candle_data(active_sym)
                
                if c_high and p_close:
                    pivots = calculate_pivots(c_high, c_low, p_close)
                    
                    # Using Fibonacci S1 & R1 as primary signal triggers (can be customized to std as well)
                    fib_s1 = pivots["fib"]["supports"][0]
                    fib_r1 = pivots["fib"]["resistances"][0]

                    raw_buy = (p_close > p_open) and (p_close <= fib_s1 + 150)
                    raw_sell = (p_close < p_open) and (p_close >= fib_r1 - 150)

                    if pos == 0:
                        if raw_buy:
                            pos = 1
                            sl = round(c_low - 50, 2)
                            entry = round(p_close, 2)
                            risk = abs(entry - sl)
                            if risk < 10: risk = 100

                            t1 = round(entry + (1 * risk), 2)
                            t2 = round(entry + (2 * risk), 2)
                            t3 = round(entry + (3 * risk), 2)
                            t4 = round(entry + (4 * risk), 2)
                            t5 = round(entry + (5 * risk), 2)

                            msg = (
                                f"🟢 <b>BUY SIGNAL GENERATED (5m Closed)!</b>\n"
                                f"Symbol: <b>{active_sym}</b>\n"
                                f"Status: <b>LONG</b>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"📍 <b>Entry Price:</b> <code>{entry}</code>\n"
                                f"🛑 <b>Stop Loss:</b> <code>{sl}</code>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"🎯 <b>Target 1:1</b> ➜ <code>{t1}</code>\n"
                                f"🎯 <b>Target 1:2</b> ➜ <code>{t2}</code>\n"
                                f"🎯 <b>Target 1:3</b> ➜ <code>{t3}</code>\n"
                                f"🎯 <b>Target 1:4</b> ➜ <code>{t4}</code>\n"
                                f"🎯 <b>Target 1:5</b> ➜ <code>{t5}</code>"
                            )
                            print(f"BUY Signal generated at Closed Price: {entry}", flush=True)
                            send_telegram_message(msg)

                        elif raw_sell:
                            pos = -1
                            sl = round(c_high + 50, 2)
                            entry = round(p_close, 2)
                            risk = abs(sl - entry)
                            if risk < 10: risk = 100

                            t1 = round(entry - (1 * risk), 2)
                            t2 = round(entry - (2 * risk), 2)
                            t3 = round(entry - (3 * risk), 2)
                            t4 = round(entry - (4 * risk), 2)
                            t5 = round(entry - (5 * risk), 2)

                            msg = (
                                f"🔴 <b>SELL SIGNAL GENERATED (5m Closed)!</b>\n"
                                f"Symbol: <b>{active_sym}</b>\n"
                                f"Status: <b>SHORT</b>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"📍 <b>Entry Price:</b> <code>{entry}</code>\n"
                                f"🛑 <b>Stop Loss:</b> <code>{sl}</code>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"🎯 <b>Target 1:1</b> ➜ <code>{t1}</code>\n"
                                f"🎯 <b>Target 1:2</b> ➜ <code>{t2}</code>\n"
                                f"🎯 <b>Target 1:3</b> ➜ <code>{t3}</code>\n"
                                f"🎯 <b>Target 1:4</b> ➜ <code>{t4}</code>\n"
                                f"🎯 <b>Target 1:5</b> ➜ <code>{t5}</code>"
                            )
                            print(f"SELL Signal generated at Closed Price: {entry}", flush=True)
                            send_telegram_message(msg)

                    last_processed_candle_time = current_5m_timestamp

            status = "LONG" if pos == 1 else ("SHORT" if pos == -1 else "NEUTRAL")
            print(f"[Scan] Symbol: {active_sym} | Live Price: {live_price} | Status: {status}", flush=True)
            print("----------------------------------------", flush=True)
            
            sleep_time = 60 - (time.time() % 60)
            time.sleep(sleep_time)

        except Exception as e:
            print(f"⚠️ Main Loop Critical Error: {e}", flush=True)
            time.sleep(10)

if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    run_kk_signal_system()
    
