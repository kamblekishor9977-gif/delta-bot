import os, time, json, requests, threading
from datetime import datetime, timezone
from http.server import HTTPServer, BaseHTTPRequestHandler
from delta_rest_client import DeltaRestClient

# ============ CONFIG ============
# 🟢 रिअल मार्केट डेटा (Candles आणि Live Price) साठी URL
DATA_URL = "https://api.india.delta.exchange"

# 🔴 ग्लोबल डेमो (demo.delta.exchange) साठी URL
EXEC_URL = "https://testnet-api.delta.exchange"

# 🔴 तुमची नवीन API Key आणि Secret 
# (स्क्रीनशॉट मधील की सुरक्षिततेसाठी डिलीट केली आहे. कृपया डेमोवरून नवीन की बनवा आणि इथे टाका)
API_KEY = "इथे_नवीन_API_KEY_टाका"  
API_SECRET = "इथे_नवीन_API_SECRET_टाका" 

TELEGRAM_BOT_TOKEN = "8895941463:AAF8I7ZgfDqcO8AlEdo_4JW8oup4JsnckPY"
TELEGRAM_CHAT_ID   = "752964344"

SYMBOLS            = ["BTCUSD"] 
RR_TARGETS         = [1, 2, 3, 4, 5]
MAX_RISK_POINTS    = 500       

client = DeltaRestClient(
    base_url=EXEC_URL, 
    api_key=API_KEY,
    api_secret=API_SECRET
)

def send_telegram_message(msg):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    p = {"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "HTML"}
    try: requests.post(url, json=p, timeout=10)
    except: pass

def get_render_ip():
    try: return requests.get('https://api.ipify.org').text
    except: return "IP Not Found"

def execute_trade(symbol, side, entry_price, sl_price, tp_price, lot_size=1):
    try:
        product_id = 27 if symbol == "BTCUSD" else None
        print(f"⏳ Placing {side} order for {symbol} (ID: {product_id})...", flush=True)
        
        params = {
            "product_id": product_id,
            "size": lot_size,
            "side": side.lower(), 
            "order_type": "market_order", 
            "bracket_stop_loss_price": str(sl_price),
            "bracket_take_profit_price": str(tp_price),
            "bracket_stop_trigger_method": "last_traded_price"
        }
        response = client.request("POST", "/v2/orders", params, auth=True)
        print(f"✅ Order Response: {response}", flush=True)
        send_telegram_message(f"⚡ <b>Auto Executed (TEST)!</b>\n{symbol} {side} (Lot: {lot_size})\nSL: {sl_price} | TP: {tp_price}")
    except Exception as e:
        error_msg = f"❌ Auto Execution Error: {e}"
        print(error_msg, flush=True)
        send_telegram_message(error_msg)

def test_connection():
    print("🧪 --- STARTING DIAGNOSTIC TEST ---", flush=True)
    print(f"🌐 Server IP: {get_render_ip()}", flush=True)
    try:
        assets = client.get_assets()
        print(f"✅ Auth Success! Assets found.", flush=True)
        send_telegram_message(f"✅ <b>API Connection Success!</b>\nRender IP: {get_render_ip()}")
        return True
    except Exception as e:
        print(f"❌ Auth Failed! Error: {e}", flush=True)
        send_telegram_message(f"🚨 <b>API Auth Failed!</b>\nError: {e}")
        return False

if __name__ == "__main__":
    print(f"🚀 TESTING MODE", flush=True)
    if test_connection():
        live_price = float(requests.get(f"{DATA_URL}/v2/tickers/BTCUSD").json()["result"]["close"])
        print(f"⚠️ FORCE TEST TRADE! Current Price: {live_price}", flush=True)
        
        side = "BUY"
        entry = live_price
        stop = round(entry - 500, 2)
        risk = abs(entry - stop)
        tg = [round(entry + risk*rr, 2) for rr in RR_TARGETS]

        print(f"✅ TEST BUY @ {entry} | SL:{stop} | Target 1: {tg[0]}", flush=True)
        execute_trade("BTCUSD", side, entry, stop, tg[0], lot_size=1)
        time.sleep(2)
        execute_trade("BTCUSD", side, entry, stop, tg[1], lot_size=1)
    else:
        print("❌ Cannot place trade. Fix API Key/IP first.", flush=True)
