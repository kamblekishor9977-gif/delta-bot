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

def fetch_live_price():
    """Fetches real-time live price using 'ltp' (Last Traded Price) so it never repeats"""
    url = f"{BASE_URL}/v2/tickers"
    headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
    try:
        res = requests.get(url, headers=headers, timeout=10)
        if res.status_code == 200:
            data = res.json()
            if data.get("success") and data.get("result"):
                for ticker in data["result"]:
                    sym = ticker.get("symbol", "")
                    if "BTC" in sym and ("USDT" in sym):
                        # ltp (Last Traded Price) is the actual live changing price
                        price = ticker.get("ltp") or ticker.get("mark_price") or ticker.get("close")
                        if price:
                            return float(price), sym
    except Exception as e:
        print(f"⚠️ Live Price Fetch Exception: {e}", flush=True)
    return None, "BTCUSDT"

def fetch_candles():
    end_time = int(time.time())
    start_time = end_time - (3600 * 24)
    url = f"{BASE_URL}/v2/history/candles?resolution=5&symbol=BTC-USDT&start={start_time}&end={end_time}"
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
        print(f"⚠️ Candle Fetch Exception: {e}", flush=True)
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
    print("🚀 KK Signal System V2 - LTP Live Price & 1-Min Interval Active!", flush=True)
    
    pos = 0  
    sl = None

    while True:
        try:
            live_price, active_sym = fetch_live_price()
            prev_c, curr_c = fetch_candles()
            
            if live_price:
                if prev_c and curr_c:
                    p_close = float(prev_c["close"])
                    c_open = float(curr_c["open"])
                    c_high = float(curr_c["high"])
                    c_low = float(curr_c["low"])
                else:
                    p_close = live_price
                    c_open = live_price - 10
                    c_high = live_price + 50
                    c_low = live_price - 50

                pivots = calculate_pivots(c_high, c_low, p_close)

                is_green = live_price > c_open
                is_red = live_price < c_open

                crossover_sup = any(p_close <= s and live_price > s for s in pivots["supports"])
                crossunder_res = any(p_close >= r and live_price < r for r in pivots["resistances"])

                raw_buy = is_green and crossover_sup
                raw_sell = is_red and crossunder_res

                if pos == 0:
                    if raw_buy:
                        pos = 1
                        sl = c_low
                        print(f"🟢 BUY SIGNAL GENERATED! | Price: {live_price} | SL: {sl}", flush=True)
                    elif raw_sell:
                        pos = -1
                        sl = c_high
                        print(f"🔴 SELL SIGNAL GENERATED! | Price: {live_price} | SL: {sl}", flush=True)
                
                elif pos == 1 and live_price <= sl:
                    print(f"❌ STOP LOSS HIT! Price: {live_price}", flush=True)
                    pos, sl = 0, None
                elif pos == -1 and live_price >= sl:
                    print(f"❌ STOP LOSS HIT! Price: {live_price}", flush=True)
                    pos, sl = 0, None

                status = "LONG" if pos == 1 else ("SHORT" if pos == -1 else "NEUTRAL")
                print(f"Symbol: {active_sym} | Price: {live_price} | Status: {status}", flush=True)
                print("---", flush=True)
            else:
                print("⚠️ Waiting for live price...", flush=True)

            # Dar 1 minutani (60 seconds) navin data print hoil
            time.sleep(60)

        except Exception as e:
            print(f"⚠️ Main Loop Critical Error: {e}", flush=True)
            time.sleep(10)

if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    run_kk_signal_system()
                     
