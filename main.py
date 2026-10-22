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
            # First item keys print karun bhuguya ki konti field ahe
            if len(results) > 0:
                print(f"Sample Item Keys: {list(results[0].keys())}", flush=True)
            
            for item in results:
                sym = str(item.get("symbol", ""))
                prod_id = str(item.get("product_id", item.get("id", "")))
                
                # Jya symbol madhe BTC ahe to print karu
                if "BTC" in sym.upper():
                    print(f"Found BTC -> Symbol: {sym} | ID: {prod_id}", flush=True)
                
                if sym == "BTCUSD" or prod_id == "27" or sym == "BTC_USD":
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
            print("BTCUSD or Product ID 27 not matched in list.", flush=True)
        else:
            print(f"API Error Response: {res}", flush=True)
    except Exception as e:
        print(f"Exception: {e}", flush=True)
    return None

def run_kk_signal_system():
    print("🚀 KK Signal System V2 - Debugging Tickers List...", flush=True)
    
    while True:
        try:
            data = fetch_market_data()
            if data:
                print(f"Success! Using Symbol: {data['symbol_used']} | Close: {data['close']}", flush=True)
            else:
                print("Warning: Market data fetch returned None.", flush=True)

            time.sleep(30)

        except Exception as e:
            print("Error in Loop occurred.", flush=True)
            time.sleep(10)

if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    run_kk_signal_system()
    
