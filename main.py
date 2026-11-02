import os, time, json, requests, threading
from datetime import datetime, timezone
from http.server import HTTPServer, BaseHTTPRequestHandler

# ============ CONFIG ============
DATA_URL = "https://api.india.delta.exchange"
# 🔴 ग्लोबल डेमो URL
EXEC_URL = "https://testnet-api.delta.exchange" 

# 🔴 तुमची नवीन API Key आणि Secret
API_KEY = "NORIVpHcccHPHVapHspKEZfLlkdMd"  
API_SECRET = "G3M3mFj5ECHZg6spYFIR88QEME8p6u2vfYb8IAeWFB1SO4Yx2Ay2ppNZ8C1H" 

TELEGRAM_BOT_TOKEN = "8895941463:AAF8I7ZgfDqcO8AlEdo_4JW8oup4JsnckPY"
TELEGRAM_CHAT_ID   = "752964344"

SYMBOLS            = ["BTCUSD"] 
RR_TARGETS         = [1, 2, 3, 4, 5]
MAX_RISK_POINTS    = 500       

def send_telegram_message(msg):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    p = {"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "HTML"}
    try: requests.post(url, json=p, timeout=10)
    except: pass

def get_render_ip():
    try: return requests.get('https://api.ipify.org').text
    except: return "IP Not Found"

# ============ 🛠️ DIRECT ORDER FUNCTION (लायब्ररी न वापरता) ============
def execute_trade(symbol, side, entry_price, sl_price, tp_price, lot_size=1):
    try:
        product_id = 27 if symbol == "BTCUSD" else None
        print(f"Placing {side} order for {symbol} (ID: {product_id})...", flush=True)
        
        # API साठी लागणारे डेटा (फक्त इंग्रजी)
        payload = {
            "product_id": product_id,
            "size": lot_size,
            "side": side.lower(),
            "order_type": "market_order",
            "bracket_stop_loss_price": str(sl_price),
            "bracket_take_profit_price": str(tp_price)
        }
        
        # सर्व्हरला थेट रिक्वेस्ट पाठवणे
        headers = {
            "api-key": API_KEY,
            "Content-Type": "application/json"
        }
        
        response = requests.post(f"{EXEC_URL}/v2/orders", json=payload, headers=headers, timeout=10)
        
        # रिस्पॉन्स तपासणे
        if response.status_code == 200:
            print(f"Order Success: {response.json()}", flush=True)
            send_telegram_message(f"⚡ <b>Auto Executed!</b>\n{symbol} {side} (Lot: {lot_size})\nSL: {sl_price} | TP: {tp_price}")
        else:
            print(f"Order Failed: {response.text}", flush=True)
            send_telegram_message(f"❌ Auto Execution Failed!\n{response.text}")
            
    except Exception as e:
        print(f"Auto Execution Error: {e}", flush=True)
        send_telegram_message(f"❌ Auto Execution Error: {e}")

def test_connection():
    print("--- STARTING DIAGNOSTIC TEST ---", flush=True)
    try:
        headers = {"api-key": API_KEY}
        response = requests.get(f"{EXEC_URL}/v2/assets", headers=headers, timeout=10)
        if response.status_code == 200:
            print("Auth Success!", flush=True)
            send_telegram_message(f"✅ <b>API Connection Success!</b>\nRender IP: {get_render_ip()}")
            return True
        else:
            print(f"Auth Failed: {response.text}", flush=True)
            send_telegram_message(f"🚨 <b>API Auth Failed!</b>\n{response.text}")
            return False
    except Exception as e:
        print(f"Auth Error: {e}", flush=True)
        send_telegram_message(f"🚨 Auth Error: {e}")
        return False

if __name__ == "__main__":
    if test_connection():
        live_price = float(requests.get(f"{DATA_URL}/v2/tickers/BTCUSD").json()["result"]["close"])
        print(f"FORCE TEST TRADE! Current Price: {live_price}", flush=True)
        
        side = "BUY"
        entry = live_price
        stop = round(entry - 500, 2)
        risk = abs(entry - stop)
        tg = [round(entry + risk*rr, 2) for rr in RR_TARGETS]

        print(f"TEST BUY @ {entry} | SL:{stop} | Target 1: {tg[0]}", flush=True)
        execute_trade("BTCUSD", side, entry, stop, tg[0], lot_size=1)
        time.sleep(2)
        execute_trade("BTCUSD", side, entry, stop, tg[1], lot_size=1)
    else:
        print("Cannot place trade. Fix API Key/IP first.", flush=True)
