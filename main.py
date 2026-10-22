import os
import time
import requests
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler

# --- RENDER PORT BINDING FIX ---
class SimpleHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"KK Signal System V2 Bot is Live & Running!")
        
    def log_message(self, format, *args):
        return

def run_web_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(('0.0.0.0', port), SimpleHandler)
    print("🌐 Dummy Web Server started to satisfy Render.", flush=True)
    server.serve_forever()

# ---------------------------------------------------------

BASE_URL = "https://api.delta.exchange"
PRODUCT_ID = "27"  # BTCUSD Contract

def fetch_market_data():
    url = f"{BASE_URL}/v2/tickers"
    try:
        response = requests.get(url, timeout=10)
        res = response.json()
        
        if res.get("success") and res.get("result"):
            results = res["result"]
            for item in results:
                p_id = str(item.get("product_id", ""))
                sym = str(item.get("symbol", ""))
                
                if p_id == PRODUCT_ID or sym == "BTCUSD":
                    close_p = float(item.get("close", 0) or item.get("mark_price", 0) or item.get("spot_price", 0))
                    high_p = float(item.get("high", 0) or close_p)
                    low_p = float(item.get("low", 0) or close_p)
                    open_p = float(item.get("open", 0) or close_p)
                    return {
                        "symbol": "BTCUSD",
                        "close": close_p,
                        "high": high_p,
                        "low": low_p,
                        "open": open_p
                    }
    except Exception as e:
        print(f"Fetch Exception: {e}", flush=True)
    return None

def calculate_pivots(high_d, low_d, close_d):
    p_std  = (high_d + low_d + close_d) / 3.0
    r1_std = (2 * p_std) - low_d
    s1_std = (2 * p_std) - high_d
    r2_std = p_std + (high_d - low_d)
    s2_std = p_std - (high_d - low_d)
    r3_std = high_d + 2 * (p_std - low_d)
    s3_std = high_d - 2 * (high_d - low_d)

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
        "resistances": [r1_fib, r2_fib, r3_fib, r1_std, r2_std, r3_std]
    }

def run_kk_signal_system():
    print("🚀 KK Signal System V2 - Standardized Logic Active...", flush=True)
    
    pos = 0  
    sl = None

    while True:
        try:
            data = fetch_market_data()
            if data:
                h, l, c, o = data["high"], data["low"], data["close"], data["open"]
                pivots = calculate_pivots(h, l, c)

                is_green = c > o
                is_red   = c < o

                # Exact Support Touch condition
                near_support = False
                for s in pivots["supports"]:
                    if l <= s and c > s:
                        near_support = True
                        break

                # Exact Resistance Touch condition
                near_resist = False
                for r in pivots["resistances"]:
                    if h >= r and c < r:
                        near_resist = True
                        break

                # BUY needs Green Candle + Support Touch
                raw_buy  = is_green and near_support
                # SELL needs Red Candle + Resistance Touch
                raw_sell = is_red and near_resist

                # SL Check
                hit_sl = False
                if sl is not None:
                    if pos == 1 and l <= sl:
                        hit_sl = True
                    elif pos == -1 and h >= sl:
                        hit_sl = True

                if hit_sl:
                    print("❌ STOP LOSS HIT! Resetting Position.", flush=True)
                    pos, sl = 0, None

                # Generate signals matching TradingView exact rules
                if pos == 0:
                    if raw_buy:
                        pos = 1
                        sl = l
                        print(f"🟢 BUY SIGNAL GENERATED! | Close: {c} | SL: {sl}", flush=True)
                    elif raw_sell:
                        pos = -1
                        sl = h
                        print(f"🔴 SELL SIGNAL GENERATED! | Close: {c} | SL: {sl}", flush=True)

                status = "LONG" if pos == 1 else ("SHORT" if pos == -1 else "NEUTRAL")
                print(f"Symbol: BTCUSD | Close: {c} | Status: {status}", flush=True)
            
            time.sleep(30)

        except Exception as e:
            print(f"Error in Loop: {e}", flush=True)
            time.sleep(10)

if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    run_kk_signal_system()
    
