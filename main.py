import os
import time
import requests
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler

class SimpleHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"KK Signal System V3.3 Exact Pattern Active & Running!")
        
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
    url = f"{BASE_URL}/v2/history/candles?resolution=5m&symbol={symbol}"
    try:
        res = requests.get(url, timeout=10)
        if res.status_code == 200:
            data = res.json()
            result = data.get("result", [])
            if data.get("success") and len(result) > 1:
                prev_candle = result[1]
                curr_candle = result[0]
                return prev_candle, curr_candle
    except Exception as e:
        print(f"⚠️ Candle Fetch Exception: {e}", flush=True)
    return None, None

def fetch_daily_ohlc(symbol="BTC-USDT"):
    url = f"{BASE_URL}/v2/history/candles?resolution=1d&symbol={symbol}"
    try:
        res = requests.get(url, timeout=10)
        if res.status_code == 200:
            data = res.json()
            result = data.get("result", [])
            if data.get("success") and len(result) > 1:
                prev_day = result[1]
                return float(prev_day["h"]), float(prev_day["l"]), float(prev_day["c"])
    except Exception as e:
        print(f"⚠️ Daily OHLC Fetch Exception: {e}", flush=True)
    return None, None, None

def run_kk_signal_system():
    print("🚀 KK Signal System V3.3 (2-Candle Exact Pattern Engine) Active!", flush=True)
    send_telegram_message("🚀 <b>KK Signal System V3.3</b> started with exact 2-Candle Pattern Logic!")
    
    pos = 0  
    sl = None
    entry_price = None
    last_processed_candle_time = None

    while True:
        try:
            live_price, active_sym = fetch_live_price()
            current_time = time.time()
            
            # Check Stop Loss live on every cycle if position is open (Fixed SL)
            if pos == 1 and live_price and live_price <= sl:
                msg = f"❌ <b>STOP LOSS HIT (LONG)!</b>\nSymbol: {active_sym}\nPrice: <code>{live_price}</code>"
                print(f"SL Hit at Price: {live_price}", flush=True)
                send_telegram_message(msg)
                pos, sl, entry_price = 0, None, None

            elif pos == -1 and live_price and live_price >= sl:
                msg = f"❌ <b>STOP LOSS HIT (SHORT)!</b>\nSymbol: {active_sym}\nPrice: <code>{live_price}</code>"
                print(f"SL Hit at Price: {live_price}", flush=True)
                send_telegram_message(msg)
                pos, sl, entry_price = 0, None, None

            # Exact 5-minute block sync (300 seconds = 5 mins)
            current_5m_timestamp = int(current_time // 300) * 300

            if last_processed_candle_time != current_5m_timestamp:
                time.sleep(2) # API indexing buffer
                
                prev_c, curr_c = fetch_recent_candles(active_sym)
                d_high, d_low, d_close = fetch_daily_ohlc(active_sym)
                
                if prev_c and curr_c and d_high:
                    p_std = (d_high + d_low + d_close) / 3.0
                    r1_std = (2 * p_std) - d_low
                    s1_std = (2 * p_std) - d_high
                    r2_std = p_std + (d_high - d_low)
                    s2_std = p_std - (d_high - d_low)
                    r3_std = d_high + 2 * (p_std - d_low)
                    s3_std = d_low - 2 * (d_high - p_std)

                    range_val = d_high - d_low
                    p_fib = p_std
                    r1_fib = p_fib + (range_val * 0.382)
                    r2_fib = p_fib + (range_val * 0.618)
                    r3_fib = p_fib + (range_val * 1.000)
                    s1_fib = p_fib - (range_val * 0.382)
                    s2_fib = p_fib - (range_val * 0.618)
                    s3_fib = p_fib - (range_val * 1.000)

                    prev_open = float(prev_c["o"])
                    prev_close = float(prev_c["c"])

                    curr_open = float(curr_c["o"])
                    curr_close = float(curr_c["c"])

                    supports = [s1_fib, s2_fib, s3_fib, s1_std, s2_std, s3_std]
                    resistances = [r1_fib, r2_fib, r3_fib, r1_std, r2_std, r3_std]

                    # User Exact Logic:
                    # BUY: Previous candle is RED and closed below support, Current candle is GREEN and closed above support
                    is_prev_red = prev_close < prev_open
                    is_prev_below_support = any(prev_close <= s for s in supports)
                    
                    is_curr_green = curr_close > curr_open
                    is_curr_above_support = any(curr_close >= s for s in supports)

                    raw_buy = (is_prev_red and is_prev_below_support) and (is_curr_green and is_curr_above_support)

                    # SELL: Previous candle is GREEN and closed above resistance, Current candle is RED and closed below resistance
                    is_prev_green = prev_close > prev_open
                    is_prev_above_resist = any(prev_close >= r for r in resistances)

                    is_curr_red = curr_close < curr_open
                    is_curr_below_resist = any(curr_close <= r for r in resistances)

                    raw_sell = (is_prev_green and is_prev_above_resist) and (is_curr_red and is_curr_below_resist)

                    # Position & Reversal Handling
                    if raw_buy and pos != 1:
                        pos = 1
                        sl = float(curr_c["l"])  # Fixed SL = Low of current signal candle
                        entry_price = curr_close
                        risk = abs(entry_price - sl)
                        if risk < 10: risk = 100

                        t1 = entry_price + (risk * 1.0)
                        t2 = entry_price + (risk * 2.0)
                        t3 = entry_price + (risk * 3.0)
                        t4 = entry_price + (risk * 4.0)
                        t5 = entry_price + (risk * 5.0)

                        msg = (
                            f"🟢 <b>BUY SIGNAL / REVERSAL GENERATED!</b>\n"
                            f"Symbol: <b>{active_sym}</b>\n"
                            f"Status: <b>LONG</b>\n"
                            f"━━━━━━━━━━━━━━━━━━━━\n"
                            f"📍 <b>Entry Price:</b> <code>{entry_price}</code>\n"
                            f"🛑 <b>Stop Loss (Fixed):</b> <code>{sl}</code>\n"
                            f"━━━━━━━━━━━━━━━━━━━━\n"
                            f"🎯 <b>Target 1:1</b> ➜ <code>{t1:.2f}</code>\n"
                            f"🎯 <b>Target 1:2</b> ➜ <code>{t2:.2f}</code>\n"
                            f"🎯 <b>Target 1:3</b> ➜ <code>{t3:.2f}</code>\n"
                            f"🎯 <b>Target 1:4</b> ➜ <code>{t4:.2f}</code>\n"
                            f"🎯 <b>Target 1:5</b> ➜ <code>{t5:.2f}</code>"
                        )
                        print(f"BUY Signal generated at Closed Price: {entry_price}", flush=True)
                        send_telegram_message(msg)

                    elif raw_sell and pos != -1:
                        pos = -1
                        sl = float(curr_c["h"])  # Fixed SL = High of current signal candle
                        entry_price = curr_close
                        risk = abs(entry_price - sl)
                        if risk < 10: risk = 100

                        t1 = entry_price - (risk * 1.0)
                        t2 = entry_price - (risk * 2.0)
                        t3 = entry_price - (risk * 3.0)
                        t4 = entry_price - (risk * 4.0)
                        t5 = entry_price - (risk * 5.0)

                        msg = (
                            f"🔴 <b>SELL SIGNAL / REVERSAL GENERATED!</b>\n"
                            f"Symbol: <b>{active_sym}</b>\n"
                            f"Status: <b>SHORT</b>\n"
                            f"━━━━━━━━━━━━━━━━━━━━\n"
                            f"📍 <b>Entry Price:</b> <code>{entry_price}</code>\n"
                            f"🛑 <b>Stop Loss (Fixed):</b> <code>{sl}</code>\n"
                            f"━━━━━━━━━━━━━━━━━━━━\n"
                            f"🎯 <b>Target 1:1</b> ➜ <code>{t1:.2f}</code>\n"
                            f"🎯 <b>Target 1:2</b> ➜ <code>{t2:.2f}</code>\n"
                            f"🎯 <b>Target 1:3</b> ➜ <code>{t3:.2f}</code>\n"
                            f"🎯 <b>Target 1:4</b> ➜ <code>{t4:.2f}</code>\n"
                            f"🎯 <b>Target 1:5</b> ➜ <code>{t5:.2f}</code>"
                        )
                        print(f"SELL Signal generated at Closed Price: {entry_price}", flush=True)
                        send_telegram_message(msg)

                    last_processed_candle_time = current_5m_timestamp

            status = "LONG" if pos == 1 else ("SHORT" if pos == -1 else "NEUTRAL")
            print(f"[Scan] Symbol: {active_sym} | Live Price: {live_price} | Status: {status}", flush=True)
            print("----------------------------------------", flush=True)
            
            time.sleep(10)

        except Exception as e:
            print(f"⚠️ Main Loop Critical Error: {e}", flush=True)
            time.sleep(5)

if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    run_kk_signal_system()
    
