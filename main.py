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

API_KEY = os.getenv("DELTA_API_KEY")
API_SECRET = os.getenv("DELTA_API_SECRET")
BASE_URL = "https://api.delta.exchange"

def fetch_market_data():
    url = f"{BASE_URL}/v2/tickers"
    try:
        response = requests.get(url)
        res = response.json()
        
        if res.get("success") and res.get("result"):
            results = res["result"]
            
            # 1st Priority: Exact BTCUSD or BTCUSDT
            for item in results:
                sym = str(item.get("symbol", ""))
                if sym in ["BTCUSD", "BTCUSDT", "BTC_USD", "BTC_USDT"]:
                    close_p = float(item.get("close", 0) or item.get("spot_price", 0) or item.get("mark_price", 0) or item.get("price", 0))
                    high_p = float(item.get("high", 0) or close_p)
                    low_p = float(item.get("low", 0) or close_p)
                    open_p = float(item.get("open", 0) or close_p)
                    return {
                        "symbol_used": sym,
                        "close": close_p,
                        "high": high_p,
                        "low": low_p,
                        "open": open_p
                    }

            # 2nd Priority: Kontihi main BTC contract jichi suruvat 'BTC' ne hote ani options/puts nahiye
            for item in results:
                sym = str(item.get("symbol", ""))
                if sym.upper() == "BTC" or (sym.upper().startswith("BTC") and "-" not in sym):
                    close_p = float(item.get("close", 0) or item.get("spot_price", 0) or item.get("mark_price", 0) or item.get("price", 0))
                    high_p = float(item.get("high", 0) or close_p)
                    low_p = float(item.get("low", 0) or close_p)
                    open_p = float(item.get("open", 0) or close_p)
                    return {
                        "symbol_used": sym,
                        "close": close_p,
                        "high": high_p,
                        "low": low_p,
                        "open": open_p
                    }

            # 3rd Fallback: First available BTC contract from the list
            for item in results:
                sym = str(item.get("symbol", ""))
                if "BTC" in sym.upper():
                    close_p = float(item.get("close", 0) or item.get("spot_price", 0) or item.get("mark_price", 0) or item.get("price", 0))
                    high_p = float(item.get("high", 0) or close_p)
                    low_p = float(item.get("low", 0) or close_p)
                    open_p = float(item.get("open", 0) or close_p)
                    return {
                        "symbol_used": sym,
                        "close": close_p,
                        "high": high_p,
                        "low": low_p,
                        "open": open_p
                    }

            print("No matching BTC contract found.", flush=True)
        else:
            print(f"API Error Response: {res}", flush=True)
    except Exception as e:
        print(f"Exception: {e}", flush=True)
    return None

def calculate_pivots(high_d, low_d, close_d):
    if None in (high_d, low_d, close_d):
        return {}
    
    p_std = (high_d + low_d + close_d) / 3.0
    r1_std = (2 * p_std) - low_d
    s1_std = (2 * p_std) - high_d
    r2_std = p_std + (high_d - low_d)
    s2_std = p_std - (high_d - low_d)
    r3_std = high_d + 2 * (p_std - low_d)
    s3_std = high_d - 2 * (high_d - low_d)

    rng = high_d - low_d
    p_fib = p_std
    r1_fib = p_fib + (rng * 0.382)
    r2_fib = p_fib + (rng * 0.618)
    r3_fib = p_fib + (rng * 1.000)
    s1_fib = p_fib - (rng * 0.382)
    s2_fib = p_fib - (rng * 0.618)
    s3_fib = p_fib - (rng * 1.000)

    return {
        "s_std": [s1_std, s2_std, s3_std],
        "r_std": [r1_std, r2_std, r3_std],
        "s_fib": [s1_fib, s2_fib, s3_fib],
        "r_fib": [r1_fib, r2_fib, r3_fib]
    }

def run_kk_signal_system():
    print("🚀 KK Signal System V2 - Active & Monitoring BTC...", flush=True)
    
    pos = 0  
    sl = None
    entry_price = None

    while True:
        try:
            data = fetch_market_data()
            if data:
                h, l, c, o = data["high"], data["low"], data["close"], data["open"]
                pivots = calculate_pivots(h, l, c)

                is_green = c > o
                is_red = c < o

                near_support = False
                for s in pivots.get('s_fib', []) + pivots.get('s_std', []):
                    if l <= s and c > s:
                        near_support = True
                        break

                near_resist = False
                for r in pivots.get('r_fib', []) + pivots.get('r_std', []):
                    if h >= r and c < r:
                        near_resist = True
                        break

                raw_buy = is_green and near_support
                raw_sell = is_red and near_resist

                hit_sl = False
                if sl is not None:
                    if pos == 1 and l <= sl:
                        hit_sl = True
                    elif pos == -1 and h >= sl:
                        hit_sl = True

                if hit_sl:
                    print("❌ STOP LOSS HIT! Position Reset.", flush=True)
                    pos, sl, entry_price = 0, None, None

                cur_pos = 0 if hit_sl else pos
                cur_sl = None if hit_sl else sl
                cur_entry = None if hit_sl else entry_price

                buy_cond = (cur_pos in [0, -1]) and raw_buy and not hit_sl
                sell_cond = (cur_pos in [0, 1]) and raw_sell and not hit_sl

                if buy_cond:
                    pos = 1
                    sl = l
                    entry_price = c
                    print("🟢 BUY SIGNAL GENERATED!", flush=True)

                elif sell_cond:
                    pos = -1
                    sl = h
                    entry_price = c
                    print("🔴 SELL SIGNAL GENERATED!", flush=True)

                else:
                    pos = cur_pos
                    sl = cur_sl
                    entry_price = cur_entry

                status = "LONG" if pos == 1 else ("SHORT" if pos == -1 else "NEUTRAL")
                print(f"Symbol: {data['symbol_used']} | Close: {c} | Status: {status}", flush=True)
            else:
                print("Warning: Failed to fetch market data.", flush=True)

            time.sleep(30)

        except Exception as e:
            print("Error in Loop occurred.", flush=True)
            time.sleep(10)

if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    run_kk_signal_system()
    
