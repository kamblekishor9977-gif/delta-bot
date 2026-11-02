import os, time, json, requests, threading
from datetime import datetime, timezone
from http.server import HTTPServer, BaseHTTPRequestHandler
from delta_rest_client import DeltaRestClient

# ============ CONFIG ============
DATA_URL = "https://api.india.delta.exchange"
EXEC_URL = "https://cdn-ind.testnet.deltaex.org" # भारतीय डेमो

API_KEY = "r0pCBvQZvaWIGXXD1WegkERvbK71rN"  
API_SECRET = "VLCnsPvjUdj8QtC3fGTNZXifKix3XQyeCiRD1t38SPDGuLw5nT1bwLFUsl3V" 

TELEGRAM_BOT_TOKEN = "8895941463:AAF8I7ZgfDqcO8AlEdo_4JW8oup4JsnckPY"
TELEGRAM_CHAT_ID   = "752964344"
STATE_FILE         = "trade_state.json"

SYMBOLS            = ["BTCUSD"] 
CANDLE_RESOLUTION  = "5m"      
LOOKBACK_CANDLES   = 10
RR_TARGETS         = [1, 2, 3, 4, 5]
SL_BUFFER_PCT      = 0.0       
MAX_RISK_POINTS    = 500       
RESET_ON_NEW_DAY   = False      

# 🔴 नवीन बदल: हे 'True' केल्यावर बॉट सिग्नल न बघता लगेच ट्रेड घेईल
FORCE_TEST_TRADE   = True  # 👈 टेस्ट करायचं असेल तर True, नाहीतर False करा

RES_SECONDS = {"1m":60,"3m":180,"5m":300,"15m":900,"30m":1800,
               "1h":3600,"2h":7200,"4h":14400,"6h":21600,"1d":86400}
BAR_SECONDS = RES_SECONDS.get(CANDLE_RESOLUTION, 300)

client = DeltaRestClient(
    base_url=EXEC_URL, 
    api_key=API_KEY,
    api_secret=API_SECRET
)

# ============ RENDER IP CHECK ============
def get_render_ip():
    try:
        return requests.get('https://api.ipify.org').text
    except:
        return "IP Not Found"

# ============ AUTO EXECUTION FUNCTION ============
def execute_trade(symbol, side, entry_price, sl_price, tp_price, lot_size=1):
    try:
        product_id = 27 if symbol == "BTCUSD" else None
        if not product_id:
            print(f"❌ Product ID not set for {symbol}", flush=True)
            return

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

# ============ 🛠️ DIAGNOSTIC TEST FUNCTION ============
def test_connection():
    print("🧪 --- STARTING DIAGNOSTIC TEST ---", flush=True)
    try:
        assets = client.get_assets()
        print(f"✅ Auth Success! Assets found.", flush=True)
        send_telegram_message(f"✅ <b>API Connection Success!</b>\nRender IP: {get_render_ip()}")
    except Exception as e:
        print(f"❌ Auth Failed! Error: {e}", flush=True)
        send_telegram_message(f"🚨 <b>API Auth Failed!</b>\nError: {e}")

# ============ DATA FETCH ============
def fetch_live_price(symbol):
    url = f"{DATA_URL}/v2/tickers/{symbol}"
    try:
        r = requests.get(url, timeout=10)
        if r.status_code == 200:
            data = r.json()
            if data.get("success") and data.get("result"):
                return float(data["result"]["close"]) 
    except Exception: pass
    return None

# ============ WEB SERVER ============
class SimpleHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers()
        self.wfile.write(b"KK Signal System V2 is Active & Running!")
    def log_message(self, *a): return

def run_web_server():
    port = int(os.environ.get("PORT", 10000))
    HTTPServer(('0.0.0.0', port), SimpleHandler).serve_forever()

# ============ TELEGRAM ============
def send_telegram_message(msg):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    p = {"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "HTML"}
    for i in range(3):
        try:
            if requests.post(url, json=p, timeout=15).status_code == 200: return
        except Exception as e:
            print(f"Telegram Retry ({i+1}/3): {e}", flush=True); time.sleep(2)

# ============ MAIN ENGINE ============
def run_kk_signal_system():
    print(f"🚀 KK Signal System V2 | BTC ONLY | TESTING MODE", flush=True)
    test_connection()

    sym = "BTCUSD"
    live_price = fetch_live_price(sym)
    
    if not live_price:
        print("❌ Live price fetch failed. Cannot force trade.", flush=True)
        return

    # 🔴 फक्त टेस्ट करण्यासाठी लॉजिक (सध्याच्या प्राईसवर)
    if FORCE_TEST_TRADE:
        print(f"⚠️ FORCE TEST TRADE ACTIVE! Current Price: {live_price}", flush=True)
        send_telegram_message(f"⚠️ <b>FORCE TEST TRADE ACTIVE!</b>\nTesting with Current Price: {live_price}")
        
        # एक सोपा लॉजिक: सध्याच्या प्राईसवर BUY घेऊ आणि ५०० पॉइंट्स खाली SL ठेवू
        side = "BUY"
        entry = live_price
        stop = round(entry - 500, 2) # ५०० पॉइंट्सचा SL
        risk = abs(entry - stop)
        
        if risk > MAX_RISK_POINTS:
             print(f"⚠️ Risk ({risk}) > {MAX_RISK_POINTS}. Adjusting SL.")
             stop = round(entry - MAX_RISK_POINTS, 2)
             risk = MAX_RISK_POINTS

        tg = [round(entry + risk*rr, 2) for rr in RR_TARGETS]

        print(f"✅ TEST BUY {sym} @ {entry} | SL:{stop} | Target 1: {tg[0]}", flush=True)
        send_telegram_message(
            f"🟢 <b>TEST BUY SIGNAL!</b>\nSymbol: <b>{sym}</b>\nStatus: <b>LONG</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📍 <b>Entry:</b> <code>{entry}</code>\n🛑 <b>Stop Loss:</b> <code>{stop}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            + "\n".join(f"🎯 <b>Target 1:{rr}</b> ➜ <code>{t}</code>" for rr,t in zip(RR_TARGETS, tg)))
        
        # २ लॉटच्या ऑर्डर्स डेमोवर पाठवा
        execute_trade(sym, side, entry, stop, tg[0], lot_size=1) # 1:1 साठी
        time.sleep(2)
        execute_trade(sym, side, entry, stop, tg[1], lot_size=1) # 1:2 साठी
        
        send_telegram_message("⏳ Test trade placed. Now changing to normal mode...")
        print("⏳ Test trade placed. Normal loop will start in next cycle.", flush=True)
    
    # टेस्ट झाल्यावर नॉर्मल लूप सुरू होईल (सध्या फक्त प्रिंट करेल)
    while True:
         print(f"[{sym}] Bot is waiting for signals (Normal Mode)...", flush=True)
         time.sleep(60)

if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    run_kk_signal_system()
