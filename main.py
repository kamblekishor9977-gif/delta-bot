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

def fetch_candles():
    """Fetches latest 5m candles by passing required start and end timestamps"""
    end_time = int(time.time())
    start_time = end_time - (3600 * 6)  # मागील ६ तासांचा डेटा
    
    url = f"{BASE_URL}/v2/history/candles?resolution=5m&symbol=BTCUSDT&start={start_time}&end={end_time}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        "Accept": "application/json"
    }
    try:
        res = requests.get(url, headers=headers, timeout=10)
        if res.status_code == 200:
            data = res.json()
            if data.get("success") and data.get("result"):
                candles = data["result"]
                if len(candles) >= 2:
                    prev_c = candles[-2]
                    curr_c = candles[-1]
                    return {
                        "prev_close": float(prev_c["close"]),
                        "curr_open": float(curr_c["open"]),
                        "curr_close": float(curr_c["close"]),
                        "curr_high": float(curr_c["high"]),
                        "curr_low": float(curr_c["low"])
                    }
        else:
            print(f"⚠️ API Error {res.status_code}: {res.text}", flush=True)
    except Exception as e:
        print(f"⚠️ Candle Fetch Error: {e}", flush=True)
    return None

def calculate_pivots(high_d, low_d, close_d):
    p_std  = (high_d + low_d + close_d) / 3.0
    r1_std = (2 * p_std) - low_d
    s1_std = (2 * p_std) - high_d

    rng = high_d - low_d
    p_fib  = p_std
    r1_fib = p_fib + (rng * 0.382)
    s1_fib = p_fib - (rng * 0.382)

    return {
        "supports": [s1_fib, s1_std, p_std],
        "resistances": [r1_fib, r1_std, p_std]
    }

def run_kk_signal_system():
    print("🚀 KK Signal System V2 - Start/End Timestamps Added!", flush=True)
    
    pos = 0  
    sl = None

    while True:
        try:
            data = fetch_candles()
            if data:
                p_close = data["prev_close"]
                c_close = data["curr_close"]
                c_open  = data["curr_open"]
                c_high  = data["curr_high"]
                c_low   = data["curr_low"]

                pivots = calculate_pivots(c_high, c_low, p_close)

                is_green = c_close > c_open
                is_red   = c_close < c_open

                crossover_sup = any(p_close <= s and c_close > s for s in pivots["supports"])
                crossunder_res = any(p_close >= r and c_close < r for r in pivots["resistances"])

                raw_buy  = is_green and crossover_sup
                raw_sell = is_red and crossunder_res

                if pos == 0:
                    if raw_buy:
                        pos = 1
                        sl = c_low
                        print(f"🟢 BUY SIGNAL GENERATED! | Close: {c_close} | SL: {sl}", flush=True)
                    elif raw_sell:
                        pos = -1
                        sl = c_high
                        print(f"🔴 SELL SIGNAL GENERATED! | Close: {c_close} | SL: {sl}", flush=True)
                
                elif pos == 1 and c_low <= sl:
                    print(f"❌ STOP LOSS HIT! Price: {c_close}", flush=True)
                    pos, sl = 0, None
                elif pos == -1 and c_high >= sl:
                    print(f"❌ STOP LOSS HIT! Price: {c_close}", flush=True)
                    pos, sl = 0, None

                status = "LONG" if pos == 1 else ("SHORT" if pos == -1 else "NEUTRAL")
                print(f"Symbol: BTCUSDT | Close: {c_close} | Status: {status}", flush=True)
                print("---", flush=True)

            time.sleep(15)

        except Exception as e:
            print(f"⚠️ Loop Error: {e}", flush=True)
            time.sleep(10)

if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    run_kk_signal_system()
    
