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

def fetch_recent_candles(symbol="BTC-USDT"):
    """Fetch recent closed candles: result[1] is previous, result[0] is latest closed"""
    url = f"{BASE_URL}/v2/history/candles?resolution=5m&symbol={symbol}"
    try:
        res = requests.get(url, timeout=10)
        if res.status_code == 200:
            data = res.json()
            result = data.get("result", [])
            if data.get("success") and len(result) > 1:
                prev_candle = result[1]  # Adhichi candle
                curr_candle = result[0]  # Aatach purna zaleleli candle
                return prev_candle, curr_candle
    except Exception as e:
        print(f"⚠️ Candle Fetch Exception: {e}", flush=True)
    return None, None

def calculate_pivots(high_d, low_d, close_d):
    p_std = (high_d + low_d + close_d) / 3.0
    rng = high_d - low_d
    p_fib = p_std
    r1_fib = p_fib + (rng * 0.382)
    s1_fib = p_fib - (rng * 0.382)
    return s1_fib, r1_fib

def run_kk_signal_system():
    print("🚀 KK Signal System V2 - Candle Confirmation Engine Active!", flush=True)
    send_telegram_message("🚀 <b>KK Signal System V2</b> started with Candle Confirmation Logic!")
    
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

            # Evaluate only when a new 5m candle closes
            if last_processed_candle_time != current_5m_timestamp:
                prev_c, curr_c = fetch_recent_candles(active_sym)
                
                if prev_c and curr_c:
                    # Use previous candle's High, Low, Close for Pivots calculation
                    p_high = float(prev_c["h"])
                    p_low = float(prev_c["l"])
                    p_close = float(prev_c["c"])
                    
                    fib_s1, fib_r1 = calculate_pivots(p_high, p_low, p_close)

                    # Current candle values (Signal generating candle)
                    curr_open = float(curr_c["o"])
                    curr_high = float(curr_c["h"])
                    curr_low = float(curr_c["l"])
                    curr_close = float(curr_c["c"])

                    prev_open = float(prev_c["o"])
                    prev_close = float(prev_c["c"])

                    # User Logic:
                    # BUY: Red candle closed near/below support, followed by Green candle closing above support
                    is_prev_red = prev_close < prev_open
                    is_curr_green = curr_close > curr_open
                    raw_buy = is_prev_red and is_curr_green and (curr_close >= fib_s1)

                    # SELL: Green candle closed near/above resistance, followed by Red candle closing below resistance
                    is_prev_green = prev_close > prev_open
                    is_curr_red = curr_close < curr_open
                    raw_sell = is_prev_green and is_curr_red and (curr_close <= fib_r1)

                    if pos == 0:
                        if raw_buy:
                            pos = 1
                            sl = round(curr_low, 2)  # Stop loss = Low of signal candle
                            entry = round(curr_close, 2)
                            risk = abs(entry - sl)
                            if risk < 10: risk = 100

                            t1 = round(entry + (1 * risk), 2)
                            t2 = round(entry + (2 * risk), 2)
                            t3 = round(entry + (3 * risk), 2)
                            t4 = round(entry + (4 * risk), 2)
                            t5 = round(entry + (5 * risk), 2)

                            msg = (
                                f"🟢 <b>BUY SIGNAL GENERATED (Confirmed)!</b>\n"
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
                            sl = round(curr_high, 2)  # Stop loss = High of signal candle
                            entry = round(curr_close, 2)
                            risk = abs(sl - entry)
                            if risk < 10: risk = 100

                            t1 = round(entry - (1 * risk), 2)
                            t2 = round(entry - (2 * risk), 2)
                            t3 = round(entry - (3 * risk), 2)
                            t4 = round(entry - (4 * risk), 2)
                            t5 = round(entry - (5 * risk), 2)

                            msg = (
                                f"🔴 <b>SELL SIGNAL GENERATED (Confirmed)!</b>\n"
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
    
