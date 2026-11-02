import os, time, json, requests, threading
from datetime import datetime, timezone
from http.server import HTTPServer, BaseHTTPRequestHandler
from delta_rest_client import DeltaRestClient

# ============ CONFIG ============
DATA_URL = "https://api.india.delta.exchange"

# 🔴 खालील दोन ओळींपैकी फक्त एक वापरा (जिथून तुम्ही की बनवली आहे ते URL):
# पर्याय १ (भारतीय डेमो): 
EXEC_URL = "https://cdn-ind.testnet.deltaex.org" 
# पर्याय २ (ग्लोबल डेमो - demo.delta.exchange): 
# EXEC_URL = "https://testnet-api.delta.exchange"

# 🛑 इथे तुमची नवीन API Key आणि Secret पेस्ट करा (कॉपी करताना स्पेस नको)
API_KEY = "r0pCBvQZvaWlGXXD1WegkERvbK71rN"  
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

# ============ 🛠️ DIAGNOSTIC TEST FUNCTION ============
def test_connection():
    print("🧪 --- STARTING DIAGNOSTIC TEST ---", flush=True)
    print(f"🔗 Using URL: {EXEC_URL}", flush=True)
    print(f"🌐 Server IP: {get_render_ip()}", flush=True)
    print(f"🔑 API Key: {API_KEY[:5]}...{API_KEY[-5:]}", flush=True)
    
    try:
        # १. वॉलेट बॅलन्स तपासणे (यामुळे API Key आणि IP चे प्रमाणीकरण होते)
        balances = client.get_balances()
        print(f"✅ Auth Success! Balances: {balances}", flush=True)
        send_telegram_message(f"✅ <b>API Connection Success!</b>\nRender IP: {get_render_ip()}")
    except Exception as e:
        print(f"❌ Auth Failed! Error: {e}", flush=True)
        send_telegram_message(f"🚨 <b>API Auth Failed!</b>\nError: {e}\n\n<i>कारणे:</i>\n१. IP व्हाईटलिस्ट केलेली नाही (Render IP: {get_render_ip()})\n२. चुकीची API Key\n३. Trading परवानगी नाही.")

# ============ AUTO EXECUTION FUNCTION ============
def execute_trade(symbol, side, entry_price, sl_price, tp_price, lot_size=1):
    try:
        products = client.get_products()
        product_id = None
        for p in products:
            if p['symbol'] == symbol:
                product_id = p['id']
                break
                
        if not product_id:
            print(f"❌ Product ID not found for {symbol}", flush=True)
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
        send_telegram_message(f"⚡ <b>Auto Executed (DEMO)!</b>\n{symbol} {side} (Lot: {lot_size})\nSL: {sl_price} | TP: {tp_price}")
            
    except Exception as e:
        error_msg = f"❌ Auto Execution Error: {e}"
        print(error_msg, flush=True)
        send_telegram_message(error_msg)

# ============ WEB SERVER ============
class SimpleHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers()
        self.wfile.write(b"KK Signal System V2 is Active & Running!")
    def log_message(self, *a): return

def run_web_server():
    port = int(os.environ.get("PORT", 10000))
    HTTPServer(('0.0.0.0', port), SimpleHandler).serve_forever()

# ============ STATE MANAGEMENT ============
def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE) as f:
                d = json.load(f)
                return ({s: d.get("pos",{}).get(s,0) for s in SYMBOLS},
                        {s: d.get("sl",{}).get(s)    for s in SYMBOLS},
                        d.get("last_bar", {}),
                        d.get("last_pivot_date", None))
        except: pass
    return {s:0 for s in SYMBOLS}, {s:None for s in SYMBOLS}, {}, None

def save_state(pos, sl, last_bar, last_pivot_date):
    try:
        with open(STATE_FILE,"w") as f: json.dump({"pos":pos, "sl":sl, "last_bar":last_bar, "last_pivot_date": last_pivot_date}, f)
    except Exception as e: print(f"State Save Error: {e}", flush=True)

# ============ TELEGRAM ============
def send_telegram_message(msg):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    p = {"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "HTML"}
    for i in range(3):
        try:
            if requests.post(url, json=p, timeout=15).status_code == 200: return
        except Exception as e:
            print(f"Telegram Retry ({i+1}/3): {e}", flush=True); time.sleep(2)

# ============ DATA FETCH ============
def fetch_candles(symbol, resolution, start_ts, end_ts, limit=500):
    url = f"{DATA_URL}/v2/history/candles"
    params = {"resolution": resolution, "symbol": symbol, "start": start_ts, "end": end_ts, "limit": limit}
    try:
        r = requests.get(url, params=params, timeout=15)
        if r.status_code == 200:
            data = r.json().get("result", []) or []
            data.sort(key=lambda x: int(x["time"]))
            return data
    except Exception: pass
    return []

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

def fetch_prev_daily_ohlc(symbol):
    now_utc = datetime.now(timezone.utc)
    start_of_today = int(now_utc.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    start = start_of_today - (10 * 86400)
    end = int(time.time())
    c = fetch_candles(symbol, "1d", start, end)
    closed_candles = [x for x in c if int(x["time"]) < start_of_today]
    if len(closed_candles) >= 1:
        p = closed_candles[-1]
        return {"high": float(p["high"]), "low": float(p["low"]), "close": float(p["close"])}
    return None

def fetch_recent_closed(symbol):
    end   = int(time.time())
    start = end - (LOOKBACK_CANDLES * BAR_SECONDS * 2)
    now   = int(time.time())
    candles = fetch_candles(symbol, CANDLE_RESOLUTION, start, end)
    return [c for c in candles if int(c["time"]) + BAR_SECONDS <= now]

# ============ PIVOT LOGIC ============
def calculate_pivots(h, l, c):
    p_std  = (h + l + c) / 3.0
    r1_std = (2 * p_std) - l
    s1_std = (2 * p_std) - h
    r2_std = p_std + (h - l)
    s2_std = p_std - (h - l)
    r3_std = h + 2 * (p_std - l)
    s3_std = h - 2 * (h - l)
    rng = h - l
    p_fib  = p_std
    r1_fib = p_fib + rng * 0.382
    r2_fib = p_fib + rng * 0.618
    r3_fib = p_fib + rng * 1.000
    s1_fib = p_fib - rng * 0.382
    s2_fib = p_fib - rng * 0.618
    s3_fib = p_fib - rng * 1.000
    return {"P_Std":round(p_std,2),"S1_Std":round(s1_std,2),"S2_Std":round(s2_std,2),"S3_Std":round(s3_std,2),
            "R1_Std":round(r1_std,2),"R2_Std":round(r2_std,2),"R3_Std":round(r3_std,2),
            "S1_Fib":round(s1_fib,2),"S2_Fib":round(s2_fib,2),"S3_Fib":round(s3_fib,2),
            "R1_Fib":round(r1_fib,2),"R2_Fib":round(r2_fib,2),"R3_Fib":round(r3_fib,2)}

def send_pivot_levels(sym, piv, prev_ohlc):
    msg = (
        f"📊 <b>Pivot Levels Updated for {sym}</b>\n"
        f"📅 <b>Prev Day OHLC:</b> H:{prev_ohlc['high']} | L:{prev_ohlc['low']} | C:{prev_ohlc['close']}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🔵 <b>Standard Pivots:</b>\n"
        f"R3: {piv['R3_Std']} | R2: {piv['R2_Std']} | R1: {piv['R1_Std']}\n"
        f"P: {piv['P_Std']}\n"
        f"S1: {piv['S1_Std']} | S2: {piv['S2_Std']} | S3: {piv['S3_Std']}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"🟡 <b>Fibonacci Pivots:</b>\n"
        f"R3: {piv['R3_Fib']} | R2: {piv['R2_Fib']} | R1: {piv['R1_Fib']}\n"
        f"P: {piv['P_Std']}\n"
        f"S1: {piv['S1_Fib']} | S2: {piv['S2_Fib']} | S3: {piv['S3_Fib']}"
    )
    print(f"--- PIVOT LEVELS {sym} ---\n{msg}", flush=True)
    send_telegram_message(msg)

# ============ SIGNAL LOGIC ============
def check_signal(prev, cur, piv):
    pc  = float(prev["close"])
    o   = float(cur["open"]);  hi = float(cur["high"])
    lo  = float(cur["low"]);   cl = float(cur["close"])
    is_green = cl > o
    is_red   = cl < o
    supports    = [piv["S1_Fib"],piv["S2_Fib"],piv["S3_Fib"], piv["S1_Std"],piv["S2_Std"],piv["S3_Std"]]
    resistances = [piv["R1_Fib"],piv["R2_Fib"],piv["R3_Fib"], piv["R1_Std"],piv["R2_Std"],piv["R3_Std"]]
    cross_support = any(pc < s and cl > s for s in supports)
    cross_resist  = any(pc > r and cl < r for r in resistances)
    raw_buy  = is_green and cross_support
    raw_sell = is_red   and cross_resist
    if raw_buy:  return "BUY",  lo, cl, "Green Candle + Crossover Support"
    if raw_sell: return "SELL", hi, cl, "Red Candle + Crossunder Resistance"
    return None

def apply_buffer(sl, side):
    if SL_BUFFER_PCT <= 0: return sl
    return sl*(1-SL_BUFFER_PCT/100) if side=="BUY" else sl*(1+SL_BUFFER_PCT/100)

# ============ MAIN ENGINE ============
def run_kk_signal_system():
    print(f"🚀 KK Signal System V2 | BTC ONLY | REAL DATA + DEMO TRADES", flush=True)
    send_telegram_message(f"🚀 <b>KK Signal System V2 (BTC ONLY)</b> Started | REAL DATA + DEMO TRADES")
    
    # 🔴 बॉट सुरू होताच डायग्नोस्टिक टेस्ट रन करा
    test_connection()

    pos, sl, last_bar, last_pivot_date = load_state()
    entry_map    = {s: None for s in SYMBOLS}
    pivots_cache = {}   
    
    while True:
        try:
            today = datetime.now(timezone.utc).date()
            ds = today.isoformat()
            
            day_of_week = datetime.now(timezone.utc).weekday()
            is_weekend = day_of_week >= 5 

            if RESET_ON_NEW_DAY and last_pivot_date and ds != last_pivot_date:
                for s in SYMBOLS:
                    pos[s], sl[s], entry_map[s] = 0, None, None
                last_bar = {}
                save_state(pos, sl, last_bar, ds)
                print("🔁 New day → state reset", flush=True)
                send_telegram_message("🔁 <b>New trading day — State Reset</b>")
            
            if last_pivot_date != ds:
                last_pivot_date = ds
                save_state(pos, sl, last_bar, last_pivot_date)

            for sym in SYMBOLS:
                if not pivots_cache.get(sym) or pivots_cache[sym]["date"] != ds:
                    d = fetch_prev_daily_ohlc(sym)
                    if not d: continue
                    piv = calculate_pivots(d["high"], d["low"], d["close"])
                    pivots_cache[sym] = {"date": ds, "pivots": piv}
                    send_pivot_levels(sym, piv, d) 
                piv = pivots_cache[sym]["pivots"]

                candles = fetch_recent_closed(sym)
                if len(candles) < 2: continue

                prev_bar, cur_bar = candles[-2], candles[-1]
                bar_time   = int(cur_bar["time"])
                live_price = fetch_live_price(sym) or float(cur_bar["close"])

                if pos[sym] != 0 and sl[sym] is not None:
                    hit = (pos[sym]==1 and live_price <= sl[sym]) or (pos[sym]==-1 and live_price >= sl[sym])
                    if hit:
                        side = "LONG" if pos[sym]==1 else "SHORT"
                        send_telegram_message(f"❌ <b>STOP LOSS HIT ({side})!</b>\nSymbol: <b>{sym}</b>\nSL: <code>{sl[sym]}</code>\nTrigger: <code>{live_price}</code>")
                        print(f"❌ SL HIT {sym} {side} @ {live_price}", flush=True)
                        pos[sym], sl[sym], entry_map[sym] = 0, None, None
                        save_state(pos, sl, last_bar, last_pivot_date)
                        continue

                if pos[sym] != 0:
                    status = "LONG" if pos[sym]==1 else "SHORT"
                    print(f"[{sym}] Live: {live_price} | {status} | E:{entry_map[sym]} SL:{sl[sym]}", flush=True)
                    continue

                if last_bar.get(sym) == bar_time:
                    print(f"[{sym}] Live: {live_price} | NEUTRAL (Waiting for new candle)", flush=True)
                    continue
                
                if is_weekend:
                    print(f"[{sym}] Live: {live_price} | WEEKEND OFF (No new trades)", flush=True)
                    continue
                
                last_bar[sym] = bar_time
                save_state(pos, sl, last_bar, last_pivot_date)
                
                sig = check_signal(prev_bar, cur_bar, piv)

                if sig:
                    typ, raw_sl, raw_entry, trigger_reason = sig
                    entry = round(raw_entry, 2)
                    stop = round(apply_buffer(raw_sl, typ), 2)
                    risk = abs(entry - stop)

                    if risk > 0:
                        if risk > MAX_RISK_POINTS:
                            print(f"⚠️ Signal Ignored: Risk ({risk}) is greater than {MAX_RISK_POINTS} points.", flush=True)
                            send_telegram_message(f"⚠️ <b>Signal Ignored (High Risk)!</b>\nSymbol: <b>{sym}</b>\nRisk: {risk} points\n(Max Allowed: {MAX_RISK_POINTS})")
                            continue 

                        if typ == "BUY":
                            pos[sym], sl[sym], entry_map[sym] = 1, stop, entry
                            tg = [round(entry + risk*rr, 2) for rr in RR_TARGETS]
                            print(f"✅ BUY {sym} @ {entry} | SL:{stop} | {trigger_reason}", flush=True)
                            send_telegram_message(
                                f"🟢 <b>BUY SIGNAL!</b>\nSymbol: <b>{sym}</b>\nStatus: <b>LONG</b>\n"
                                f"📌 <b>Trigger:</b> {trigger_reason}\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"📍 <b>Entry:</b> <code>{entry}</code>\n🛑 <b>Stop Loss:</b> <code>{stop}</code>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                + "\n".join(f"🎯 <b>Target 1:{rr}</b> ➜ <code>{t}</code>" for rr,t in zip(RR_TARGETS, tg)))
                            
                            execute_trade(sym, "BUY", entry, stop, tg[0], lot_size=1)
                            time.sleep(2)
                            execute_trade(sym, "BUY", entry, stop, tg[1], lot_size=1)
                            
                        elif typ == "SELL":
                            pos[sym], sl[sym], entry_map[sym] = -1, stop, entry
                            tg = [round(entry - risk*rr, 2) for rr in RR_TARGETS]
                            print(f"✅ SELL {sym} @ {entry} | SL:{stop} | {trigger_reason}", flush=True)
                            send_telegram_message(
                                f"🔴 <b>SELL SIGNAL!</b>\nSymbol: <b>{sym}</b>\nStatus: <b>SHORT</b>\n"
                                f"📌 <b>Trigger:</b> {trigger_reason}\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"📍 <b>Entry:</b> <code>{entry}</code>\n🛑 <b>Stop Loss:</b> <code>{stop}</code>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                + "\n".join(f"🎯 <b>Target 1:{rr}</b> ➜ <code>{t}</code>" for rr,t in zip(RR_TARGETS, tg)))
                            
                            execute_trade(sym, "SELL", entry, stop, tg[0], lot_size=1)
                            time.sleep(2)
                            execute_trade(sym, "SELL", entry, stop, tg[1], lot_size=1)
                        
                        save_state(pos, sl, last_bar, last_pivot_date)

            print("-"*40, flush=True)
            time.sleep(60)

        except Exception as e:
            print(f"⚠️ Critical Error: {e}", flush=True)
            time.sleep(10)

if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    run_kk_signal_system()
