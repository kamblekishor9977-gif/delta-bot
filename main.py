import os
import time
import requests
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler

class SimpleHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"KK Signal System Multi-Coin Strict Candle Low/High Active!")
        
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

def fetch_closed_candles(symbol="BTC-USDT"):
    url = f"{BASE_URL}/v2/history/candles?resolution=5m&symbol={symbol}&limit=5"
    try:
        res = requests.get(url, timeout=10)
        if res.status_code == 200:
            data = res.json()
            result = data.get("result", [])
            if data.get("success") and len(result) > 2:
                return result[2], result[1]  # prev_closed, curr_closed
    except Exception as e:
        print(f"⚠️ Candle Fetch Exception ({symbol}): {e}", flush=True)
    return None, None

def fetch_live_price(symbol="BTC-USDT"):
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
                    if sym == symbol or sym.replace("_", "-") == symbol:
                        price = ticker.get("ltp") or ticker.get("mark_price") or ticker.get("close")
                        if price:
                            return float(price)
    except Exception as e:
        print(f"⚠️ Live Price Fetch Exception ({symbol}): {e}", flush=True)
    return None

def run_kk_signal_system():
    print("🚀 KK Signal System Multi-Coin (Real Candle Low/High) Active!", flush=True)
    send_telegram_message("🚀 <b>KK Signal System</b> Multi-Coin (Real Candle SL) Started!")
    
    symbols = ["BTC-USDT", "ETH-USDT"]
    pos = {"BTC-USDT": 0, "ETH-USDT": 0}
    sl = {"BTC-USDT": None, "ETH-USDT": None}
    last_processed_time = {"BTC-USDT": None, "ETH-USDT": None}

    while True:
        try:
            for symbol in symbols:
                prev_c, curr_c = fetch_closed_candles(symbol)
                live_price = fetch_live_price(symbol)

                if prev_c and curr_c:
                    curr_candle_time = curr_c.get("time")

                    # Check for new 5m closed candle
                    if last_processed_time[symbol] != curr_candle_time:
                        p_open, p_close = float(prev_c["o"]), float(prev_c["c"])
                        c_open, c_close = float(curr_c["o"]), float(curr_c["c"])

                        is_green = c_close > c_open
                        is_red = c_close < c_open

                        # Simple trend condition based on closed candle structure
                        raw_buy = is_green and (c_close > p_close)
                        raw_sell = is_red and (c_close < p_close)

                        if pos[symbol] == 0:
                            if raw_buy:
                                pos[symbol] = 1
                                sl[symbol] = float(curr_c["l"])  # Exact Low of signal candle
                                entry = c_close
                                risk = abs(entry - sl[symbol])
                                if risk == 0: risk = 10  # safety fallback

                                t1 = round(entry + (risk * 1.0), 2)
                                t2 = round(entry + (risk * 2.0), 2)
                                t3 = round(entry + (risk * 3.0), 2)
                                t4 = round(entry + (risk * 4.0), 2)
                                t5 = round(entry + (risk * 5.0), 2)

                                msg = (
                                    f"🟢 <b>BUY SIGNAL ({symbol})!</b>\n"
                                    f"Status: <b>LONG</b>\n"
                                    f"━━━━━━━━━━━━━━━━━━━━\n"
                                    f"📍 <b>Entry Price:</b> <code>{entry}</code>\n"
                                    f"🛑 <b>Stop Loss:</b> <code>{sl[symbol]}</code>\n"
                                    f"━━━━━━━━━━━━━━━━━━━━\n"
                                    f"🎯 <b>T1:</b> <code>{t1}</code> | <b>T2:</b> <code>{t2}</code>\n"
                                    f"🎯 <b>T3:</b> <code>{t3}</code> | <b>T4:</b> <code>{t4}</code>\n"
                                    f"🎯 <b>T5:</b> <code>{t5}</code>"
                                )
                                print(f"BUY Signal generated for {symbol} at {entry} with SL {sl[symbol]}", flush=True)
                                send_telegram_message(msg)

                            elif raw_sell:
                                pos[symbol] = -1
                                sl[symbol] = float(curr_c["h"])  # Exact High of signal candle
                                entry = c_close
                                risk = abs(sl[symbol] - entry)
                                if risk == 0: risk = 10  # safety fallback

                                t1 = round(entry - (risk * 1.0), 2)
                                t2 = round(entry - (risk * 2.0), 2)
                                t3 = round(entry - (risk * 3.0), 2)
                                t4 = round(entry - (risk * 4.0), 2)
                                t5 = round(entry - (5 * risk), 2)

                                msg = (
                                    f"🔴 <b>SELL SIGNAL ({symbol})!</b>\n"
                                    f"Status: <b>SHORT</b>\n"
                                    f"━━━━━━━━━━━━━━━━━━━━\n"
                                    f"📍 <b>Entry Price:</b> <code>{entry}</code>\n"
                                    f"🛑 <b>Stop Loss:</b> <code>{sl[symbol]}</code>\n"
                                    f"━━━━━━━━━━━━━━━━━━━━\n"
                                    f"🎯 <b>T1:</b> <code>{t1}</code> | <b>T2:</b> <code>{t2}</code>\n"
                                    f"🎯 <b>T3:</b> <code>{t3}</code> | <b>T4:</b> <code>{t4}</code>\n"
                                    f"🎯 <b>T5:</b> <code>{t5}</code>"
                                )
                                print(f"SELL Signal generated for {symbol} at {entry} with SL {sl[symbol]}", flush=True)
                                send_telegram_message(msg)

                        last_processed_time[symbol] = curr_candle_time

                # Live Stop Loss check on every tick
                if live_price and sl[symbol] is not None:
                    if pos[symbol] == 1 and live_price <= sl[symbol]:
                        msg = f"❌ <b>STOP LOSS HIT (LONG - {symbol})!</b>\nPrice: <code>{live_price}</code>"
                        print(f"SL Hit for {symbol} at {live_price}", flush=True)
                        send_telegram_message(msg)
                        pos[symbol] = 0
                        sl[symbol] = None

                    elif pos[symbol] == -1 and live_price >= sl[symbol]:
                        msg = f"❌ <b>STOP LOSS HIT (SHORT - {symbol})!</b>\nPrice: <code>{live_price}</code>"
                        print(f"SL Hit for {symbol} at {live_price}", flush=True)
                        send_telegram_message(msg)
                        pos[symbol] = 0
                        sl[symbol] = None

                status_str = "LONG" if pos[symbol] == 1 else ("SHORT" if pos[symbol] == -1 else "NEUTRAL")
                print(f"[Scan] {symbol} | Price: {live_price} | Status: {status_str}", flush=True)

            print("----------------------------------------", flush=True)
            time.sleep(25)

        except Exception as e:
            print(f"⚠️ Main Loop Critical Error: {e}", flush=True)
            time.sleep(10)

if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    run_kk_signal_system()
    
