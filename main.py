import os
import time
import requests
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler

class SimpleHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"KK Signal System Debug Mode Active & Running!")
        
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
                return result[1], result[0]  # prev_candle, curr_candle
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
    print("🚀 KK Signal System Debug Version Active!", flush=True)
    send_telegram_message("🚀 <b>KK Signal System Debug Mode</b> started!")
    
    pos = 0  
    sl = None
    entry_price = None
    last_processed_candle_time = None

    while True:
        try:
            live_price, active_sym = fetch_live_price()
            current_time = time.time()
            
            # 1. Fixed SL Hit Check on every live tick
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

            # 2. Exact 5-minute candle close block
            current_5m_timestamp = int(current_time // 300) * 300

            if last_processed_candle_time != current_5m_timestamp:
                time.sleep(3) # Buffer for API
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

                    p_open, p_close = float(prev_c["o"]), float(prev_c["c"])
                    c_open, c_close = float(curr_c["o"]), float(curr_c["c"])

                    supports = [s1_fib, s2_fib, s3_fib, s1_std, s2_std, s3_std]
                    resistances = [r1_fib, r2_fib, r3_fib, r1_std, r2_std, r3_std]

                    # Detailed Debug Prints for verification
                    print(f"--- 📊 5M CANDLE EVALUATION ---", flush=True)
                    print(f"Prev Candle: Open={p_open}, Close={p_close} | Curr Candle: Open={c_open}, Close={c_close}", flush=True)
                    print(f"Key Supports: S1_Fib={s1_fib:.2f}, S1_Std={s1_std:.2f}", flush=True)
                    print(f"Key Resistances: R1_Fib={r1_fib:.2f}, R1_Std={r1_std:.2f}", flush=True)

                    is_prev_red = p_close < p_open
                    is_prev_below_sup = any(p_close <= (s + 60) for s in supports)
                    is_curr_green = c_close > c_open
                    is_curr_above_sup = any(c_close >= (s - 60) for s in supports)

                    raw_buy = (is_prev_red and is_prev_below_sup) and (is_curr_green and is_curr_above_sup)

                    is_prev_green = p_close > p_open
                    is_prev_above_res = any(p_close >= (r - 60) for r in resistances)
                    is_curr_red = c_close < c_open
                    is_curr_below_res = any(c_close <= (r + 60) for r in resistances)

                    raw_sell = (is_prev_green and is_prev_above_res) and (is_curr_red and is_curr_below_res)

                    print(f"Raw Buy Signal: {raw_buy} | Raw Sell Signal: {raw_sell}", flush=True)

                    if raw_buy and pos != 1:
                        pos = 1
                        sl = float(curr_c["l"])
                        entry_price = c_close
                        risk = abs(entry_price - sl)
                        if risk < 10: risk = 100

                        t1, t2, t3, t4, t5 = entry_price + (risk * 1), entry_price + (risk * 2), entry_price + (risk * 3), entry_price + (risk * 4), entry_price + (risk * 5)

                        msg = (
                            f"🟢 <b>BUY SIGNAL GENERATED!</b>\n"
                            f"Symbol: <b>{active_sym}</b>\n"
                            f"Status: <b>LONG</b>\n"
                            f"━━━━━━━━━━━━━━━━━━━━\n"
                            f"📍 <b>Entry:</b> <code>{entry_price}</code>\n"
                            f"🛑 <b>Fixed SL:</b> <code>{sl}</code>\n"
                            f"━━━━━━━━━━━━━━━━━━━━\n"
                            f"🎯 <b>T1:</b> <code>{t1:.2f}</code> | <b>T2:</b> <code>{t2:.2f}</code>\n"
                            f"🎯 <b>T3:</b> <code>{t3:.2f}</code> | <b>T4:</b> <code>{t4:.2f}</code>\n"
                            f"🎯 <b>T5:</b> <code>{t5:.2f}</code>"
                        )
                        print(f"BUY Triggered at {entry_price}", flush=True)
                        send_telegram_message(msg)

                    elif raw_sell and pos != -1:
                        pos = -1
                        sl = float(curr_c["h"])
                        entry_price = c_close
                        risk = abs(entry_price - sl)
                        if risk < 10: risk = 100

                        t1, t2, t3, t4, t5 = entry_price - (risk * 1), entry_price - (risk * 2), entry_price - (risk * 3), entry_price - (risk * 4), entry_price - (risk * 5)

                        msg = (
                            f"🔴 <b>SELL SIGNAL GENERATED!</b>\n"
                            f"Symbol: <b>{active_sym}</b>\n"
                            f"Status: <b>SHORT</b>\n"
                            f"━━━━━━━━━━━━━━━━━━━━\n"
                            f"📍 <b>Entry:</b> <code>{entry_price}</code>\n"
                            f"🛑 <b>Fixed SL:</b> <code>{sl}</code>\n"
                            f"━━━━━━━━━━━━━━━━━━━━\n"
                            f"🎯 <b>T1:</b> <code>{t1:.2f}</code> | <b>T2:</b> <code>{t2:.2f}</code>\n"
                            f"🎯 <b>T3:</b> <code>{t3:.2f}</code> | <b>T4:</b> <code>{t4:.2f}</code>\n"
                            f"🎯 <b>T5:</b> <code>{t5:.2f}</code>"
                        )
                        print(f"SELL Triggered at {entry_price}", flush=True)
                        send_telegram_message(msg)

                    last_processed_candle_time = current_5m_timestamp

            status = "LONG" if pos == 1 else ("SHORT" if pos == -1 else "NEUTRAL")
            print(f"[Scan] Symbol: {active_sym} | Live Price: {live_price} | Status: {status}", flush=True)
            
            time_to_next_5m = 300 - (time.time() % 300)
            time.sleep(time_to_next_5m + 2)

        except Exception as e:
            print(f"⚠️ Main Loop Critical Error: {e}", flush=True)
            time.sleep(10)

if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    run_kk_signal_system()
                        
