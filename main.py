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
    """Calculates Standard and Fibonacci Pivots matching Pine Script logic"""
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
    print("🚀 KK Signal System V2 (TradingView Mirrored Bot) Started Successfully!", flush=True)
    
    pos = 0  
    sl = None
    entry_price = None
    last_processed_minute = -1

    while True:
        try:
            current_time = time.time()
            current_minute = int(current_time // 60)
            
            # Match 5-minute candle interval check
            is_new_5m_candle = (current_minute % 5 == 0) and (current_minute != last_processed_minute)

            data = fetch_market_data()
            if data:
                h, l, c, o = data["high"], data["low"], data["close"], data["open"]
                pivots = calculate_pivots(h, l, c)

                is_green = c > o
                is_red   = c < o

                # Touch or Crossover Conditions matching your Pine script
                near_support = False
                for s in pivots["supports"]:
                    if (l <= s and c > s):
                        near_support = True
                        break

                near_resist = False
                for r in pivots["resistances"]:
                    if (h >= r and c < r):
                        near_resist = True
                        break

                raw_buy  = is_green and near_support
                raw_sell = is_red and near_resist

                # Safe Stop Loss Hit Check
                hit_sl = False
                if sl is not None:
                    if pos == 1 and c <= sl:
                        hit_sl = True
                    elif pos == -1 and c >= sl:
                        hit_sl = True

                if hit_sl:
                    print(f"❌ STOP LOSS HIT! Price: {c} | SL was: {sl} | Position Reset to NEUTRAL", flush=True)
                    pos, sl, entry_price = 0, None, None
                    last_processed_minute = current_minute

                # Generate signals matching your TradingView logic (Neutral or opposite switch on new 5m candle)
                buy_cond  = (pos == 0 or pos == -1) and raw_buy and is_new_5m_candle
                sell_cond = (pos == 0 or pos == 1) and raw_sell and is_new_5m_candle

                if buy_cond:
                    pos = 1
                    entry_price = c
                    sl = l  // Or custom buffer SL
                    last_processed_minute = current_minute
                    
                    # Calculate Targets 1:1 to 1:5
                    risk = abs(entry_price - sl)
                    t1 = entry_price + (risk * 1.0)
                    t2 = entry_price + (risk * 2.0)
                    t3 = entry_price + (risk * 3.0)
                    t4 = entry_price + (risk * 4.0)
                    t5 = entry_price + (risk * 5.0)
                    
                    print(f"🟢 BUY SIGNAL GENERATED! | Entry: {c} | SL: {sl} | T1: {t1:.2f} | T5: {t5:.2f}", flush=True)

                elif sell_cond:
                    pos = -1
                    entry_price = c
                    sl = h 
                    last_processed_minute = current_minute
                    
                    # Calculate Targets 1:1 to 1:5
                    risk = abs(entry_price - sl)
                    t1 = entry_price - (risk * 1.0)
                    t2 = entry_price - (risk * 2.0)
                    t3 = entry_price - (risk * 3.0)
                    t4 = entry_price - (risk * 4.0)
                    t5 = entry_price - (risk * 5.0)
                    
                    print(f"🔴 SELL SIGNAL GENERATED! | Entry: {c} | SL: {sl} | T1: {t1:.2f} | T5: {t5:.2f}", flush=True)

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
    
