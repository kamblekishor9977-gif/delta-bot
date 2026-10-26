import os
import time
import requests
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler

class SimpleHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"KK Debug Symbol Engine Active!")
        
    def log_message(self, format, *args):
        return

def run_web_server():
    port = int(os.environ.get("PORT", 10000))
    server = HTTPServer(('0.0.0.0', port), SimpleHandler)
    server.serve_forever()

BASE_URL = "https://api.delta.exchange"

def check_delta_symbols():
    print("🔍 Fetching Delta Exchange Symbols...", flush=True)
    url = f"{BASE_URL}/v2/tickers"
    try:
        res = requests.get(url, timeout=10)
        if res.status_code == 200:
            data = res.json()
            if data.get("success") and data.get("result"):
                for ticker in data["result"]:
                    sym = ticker.get("symbol") or ticker.get("contract_symbol", "")
                    if "BTC" in sym or "ETH" in sym:
                        print(f"👉 Found Symbol: {sym} | Data: {ticker}", flush=True)
    except Exception as e:
        print(f"⚠️ Error: {e}", flush=True)

if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    while True:
        check_delta_symbols()
        time.sleep(30)
        
