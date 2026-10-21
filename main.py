import os
import time
import requests
import pandas as pd
import numpy as np
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler

# --- RENDER PORT BINDING FIX (Web Service Requirement) ---
class SimpleHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"KK Signal System V2 Bot is Live & Running!")
        
    def log_message(self, format, *args):
        return # Suppress HTTP access logs to keep console clean

def run_web_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(('0.0.0.0', port), SimpleHandler)
    print(f"🌐 Dummy Web Server started on port {port} to satisfy Render.")
    server.serve_forever()

# Start the tiny web server in a background thread so Render stays happy
threading.Thread(target=run_web_server, daemon=True).start()
# ---------------------------------------------------------

# Delta Exchange Credentials
API_KEY = os.getenv("DELTA_API_KEY")
API_SECRET = os.getenv("DELTA_API_SECRET")
BASE_URL = "https://api.delta.exchange"

# Settings
SYMBOL = "BTCUSD"
RESOLUTION = "5m"

# Risk Reward Targets (RR)
RR1, RR2, RR3, RR4, RR5 = 1.0, 2.0, 3.0, 4.0, 5.0

def fetch_candles(symbol, resolution, limit=100):
    url = f"{BASE_URL}/v2/history/candles"
    params = {"resolution": resolution, "symbol": symbol, "limit": limit}
    try:
        res = requests.get(url, params=params).json()
        if res.get("success"):
            df = pd.DataFrame(res["result"])
            df['time'] = pd.to_datetime(df['time'], unit='s')
            df['open'] = df['open'].astype(float)
            df['high'] = df['high'].astype(float)
            df['low'] = df['low'].astype(float)
            df['close'] = df['close'].astype(float)
            df = df.sort_values('time').reset_index(drop=True)
            return df
    except Exception as e:
        print(f"Candle Fetch Error: {e}")
    return None

def fetch_prev_day_levels(symbol):
    """Previous Day High, Low, Close derived from Daily Candles"""
    df_d = fetch_candles(symbol, "1d", limit=3)
    if df_d is not None and len(df_d) >= 2:
        prev_day = df_d.iloc[-2]
        return prev_day['high'], prev_day['low'], prev_day['close']
    return None, None, None

def calculate_pivots(high_d, low_d, close_d):
    if None in (high_d, low_d, close_d):
        return {}
    
    # Standard Pivots
    p_std = (high_d + low_d + close_d) / 3.0
    r1_std = (2 * p_std) - low_d
    s1_std = (2 * p_std) - high_d
    r2_std = p_std + (high_d - low_d)
    s2_std = p_std - (high_d - low_d)
    r3_std = high_d + 2 * (p_std - low_d)
    s3_std = high_d - 2 * (high_d - low_d)

    # Fibonacci Pivots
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
    print("🚀 KK Signal System V2 - Bot Online & Monitoring Delta Exchange...")
    
    pos = 0  # 0: NEUTRAL, 1: LONG, -1: SHORT
    sl = None
    entry_price = None

    while True:
        try:
            high_d, low_d, close_d = fetch_prev_day_levels(SYMBOL)
            pivots = calculate_pivots(high_d, low_d, close_d)
            df = fetch_candles(SYMBOL, RESOLUTION)

            if df is not None and not df.empty and pivots:
                latest = df.iloc[-1]
                prev = df.iloc[-2]

                o, h, l, c = latest['open'], latest['high'], latest['low'], latest['close']
                prev_c = prev['close']

                is_green = c > o
                is_red = c < o

                # Touch/Crossover Support Check
                near_support = False
                for s in pivots['s_fib'] + pivots['s_std']:
                    if (prev_c <= s and c > s) or (l <= s and c > s):
                        near_support = True
                        break

                # Touch/Crossover Resistance Check
                near_resist = False
                for r in pivots['r_fib'] + pivots['r_std']:
                    if (prev_c >= r and c < r) or (h >= r and c < r):
                        near_resist = True
                        break

                raw_buy = is_green and near_support
                raw_sell = is_red and near_resist

                # Stop Loss Hit Check
                hit_sl = False
                if sl is not None:
                    if pos == 1 and l <= sl:
                        hit_sl = True
                    elif pos == -1 and h >= sl:
                        hit_sl = True

                if hit_sl:
                    print(f"❌ STOP LOSS HIT at {c}! Position Reset.")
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
                    risk = abs(entry_price - sl)
                    print(f"\n🟢 BUY SIGNAL GENERATED! | Entry: {entry_price:.2f} | SL: {sl:.2f}")
                    print(f"🎯 Targets -> T1: {entry_price+(risk*RR1):.2f} | T2: {entry_price+(risk*RR2):.2f} | T3: {entry_price+(risk*RR3):.2f}")

                elif sell_cond:
                    pos = -1
                    sl = h
                    entry_price = c
                    risk = abs(entry_price - sl)
                    print(f"\n🔴 SELL SIGNAL GENERATED! | Entry: {entry_price:.2f} | SL: {sl:.2f}")
                    print(f"🎯 Targets -> T1: {entry_price-(risk*RR1):.2f} | T2: {entry_price-(risk*RR2):.2f} | T3: {entry_price-(risk*RR3):.2f}")

                else:
                    pos = cur_pos
                    sl = cur_sl
                    entry_price = cur_entry

                status = "LONG 🟢" if pos == 1 else ("SHORT 🔴" if pos == -1 else "NEUTRAL ⚪")
                print(f"[{time.strftime('%H:%M:%S')}] {SYMBOL} | Close: {c:.2f} | Status: {status} | Entry: {entry_price} | SL: {sl}")

            time.sleep(30) # Scan every 30 seconds

        except Exception as e:
            print(f"Error in Loop: {e}")
            time.sleep(10)

if __name__ == "__main__":
    run_kk_signal_system()
    
