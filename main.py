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
        self.wfile.write(b"KK Signal System Updated Bot is Live & Running!")
        
    def log_message(self, format, *args):
        return

def run_web_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(('0.0.0.0', port), SimpleHandler)
    print("🌐 Web Server started on Render.", flush=True)
    server.serve_forever()

# ---------------------------------------------------------

BASE_URL = "https://api.delta.exchange"

def fetch_market_data():
    """Fetches live BTCUSD Perpetual ticker data from Delta Exchange"""
    url = f"{BASE_URL}/v2/tickers"
    try:
        response = requests.get(url, timeout=10)
        res = response.json()
        
        if res.get("success") and res.get("result"):
            results = res["result"]
            for item in results:
                sym = str(item.get("symbol", "")).upper()
                if "BTC" in sym and "USD" in sym:
                    close_p = float(item.get("close", 0) or item.get("mark_price", 0) or item.get("spot_price", 0))
                    high_p = float(item.get("high", 0) or close_p)
                    low_p = float(item.get("low", 0) or close_p)
                    open_p = float(item.get("open", 0) or close_p)
                    
                    if close_p > 0:
                        return {
                            "symbol": sym,
                            "close": close_p,
                            "high": high_p,
                            "low": low_p,
                            "open": open_p
                        }
    except Exception as e:
        print(f"Fetch Exception: {e}", flush=True)
    return None

def calculate_pivots(high_d, low_d, close_d):
    """Calculates Standard and Fibonacci Pivots matching your updated Pine script"""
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
    print("🚀 KK Signal System Updated (Crossover Logic) Started Successfully!", flush=True)
    
    pos = 0  
    sl = None
    entry_price = None
    prev_close = None

    while True:
        try:
            data = fetch_market_data()
            if data:
                h, l, c, o = data["high"], data["low"], data["close"], data["open"]
                
                if prev_close is None:
                    prev_close = c

                pivots = calculate_pivots(h, l, c)

                is_green = c > o
                is_red   = c < o

                # Simulating ta.crossover and ta.crossunder from your updated script
                crossover_support = False
                for s in pivots["supports"]:
                    if prev_close <= s and c > s:
                        crossover_support = True
                        break

                crossunder_resist = False
                for r in pivots["resistances"]:
                    if prev_close >= r and c < r:
                        crossunder_resist = True
                        break

                raw_buy  = is_green and crossover_support
                raw_sell = is_red and crossunder_resist

                # Stop Loss Hit Check
                hit_sl = False
                if sl is not None:
                    if pos == 1 and l <= sl:
                        hit_sl = True
                    elif pos == -1 and h >= sl:
                        hit_sl = True

                # Position State Management mirroring your Pine script logic
                next_pos = pos
                next_sl = sl
                next_entry = entry_price

                if hit_sl:
                    print(f"❌ STOP LOSS HIT! Price: {c} | SL was: {sl} | Reset to NEUTRAL", flush=True)
                    next_pos = 0
                    next_sl = None
                    next_entry = None
                elif pos == 0:
                    if raw_buy:
                        next_pos = 1
                        next_sl = l
                        next_entry = c
                        risk = abs(next_entry - next_sl)
                        t1 = next_entry + (risk * 1.0)
                        t5 = next_entry + (risk * 5.0)
                        print(f"🟢 BUY SIGNAL GENERATED! | Entry: {c} | SL: {next_sl} | T1: {t1:.2f} | T5: {t5:.2f}", flush=True)
                    elif raw_sell:
                        next_pos = -1
                        next_sl = h
                        next_entry = c
                        risk = abs(next_entry - next_sl)
                        t1 = next_entry - (risk * 1.0)
                        t5 = next_entry - (risk * 5.0)
                        print(f"🔴 SELL SIGNAL GENERATED! | Entry: {c} | SL: {next_sl} | T1: {t1:.2f} | T5: {t5:.2f}", flush=True)

                pos = next_pos
                sl = next_sl
                entry_price = next_entry
                prev_close = c

                status = "LONG" if pos == 1 else ("SHORT" if pos == -1 else "NEUTRAL")
                print(f"Symbol: {data['symbol']} | Close: {c} | Status: {status}", flush=True)
            
            else:
                print("⚠️ Warning: Failed to fetch market data from Delta.", flush=True)

            time.sleep(30)

        except Exception as e:
            print(f"⚠️ Loop Exception: {e}", flush=True)
            time.sleep(10)

if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    run_kk_signal_system()
    
