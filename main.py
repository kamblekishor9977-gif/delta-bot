import os, time, json, requests, threading
from datetime import datetime, timezone
from http.server import HTTPServer, BaseHTTPRequestHandler

# ============ CONFIG ============
BASE_URL = "https://api.india.delta.exchange" 
TELEGRAM_BOT_TOKEN = "8895941463:AAF8I7ZgfDqcO8AlEdo_4JW8oup4JsnckPY"
TELEGRAM_CHAT_ID   = "752964344"
STATE_FILE         = "trade_state.json"

SYMBOLS            = ["BTCUSD", "ETHUSD"] 
CANDLE_RESOLUTION  = "5m"      
LOOKBACK_CANDLES   = 10
RR_TARGETS         = [1, 2, 3, 4, 5]
SL_BUFFER_PCT      = 0.0       
RESET_ON_NEW_DAY   = True      

RES_SECONDS = {"1m":60,"3m":180,"5m":300,"15m":900,"30m":1800,
               "1h":3600,"2h":7200,"4h":14400,"6h":21600,"1d":86400}
BAR_SECONDS = RES_SECONDS.get(CANDLE_RESOLUTION, 300)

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
                        d.get("last_bar", {}))
        except: pass
    return {s:0 for s in SYMBOLS}, {s:None for s in SYMBOLS}, {}

def save_state(pos, sl, last_bar):
    try:
        with open(STATE_FILE,"w") as f: json.dump({"pos":pos, "sl":sl, "last_bar":last_bar}, f)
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
    url = f"{BASE_URL}/v2/history/candles"
    params = {"resolution": resolution, "symbol": symbol, "start": start_ts, "end": end_ts, "limit": limit}
    try:
        r = requests.get(url, params=params, timeout=15)
        if r.status_code == 200:
            return r.json().get("result", []) or []
    except Exception: pass
    return []

def fetch_live_price(symbol):
    url = f"{BASE_URL}/v2/tickers/{symbol}"
    try:
        r = requests.get(url, timeout=10)
        if r.status_code == 200:
            data = r.json()
            if data.get("success") and data.get("result"):
                return float(data["result"]["close"]) 
    except Exception: pass
    return None

def fetch_prev_daily_ohlc(symbol):
    end, start = int(time.time()), int(time.time()) - 10*24*3600
    c = fetch_candles(symbol, "1d", start, end)
    if len(c) >= 2:
        p = c[-2]  
        return {"high": float(p["high"]), "low": float(p["low"]), "close": float(p["close"])}
    return None

def fetch_recent_closed(symbol):
    end   = int(time.time())
    start = end - (LOOKBACK_CANDLES * BAR_SECONDS * 2)
    now   = int(time.time())
    candles = fetch_candles(symbol, CANDLE_RESOLUTION, start, end)
    return [c for c in candles if int(c["time"]) + BAR_SECONDS <= now]

# ============ PIVOT & SIGNAL LOGIC ============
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

    return {"S1_Std":s1_std,"S2_Std":s2_std,"S3_Std":s3_std,
            "R1_Std":r1_std,"R2_Std":r2_std,"R3_Std":r3_std,
            "S1_Fib":s1_fib,"S2_Fib":s2_fib,"S3_Fib":s3_fib,
            "R1_Fib":r1_fib,"R2_Fib":r2_fib,"R3_Fib":r3_fib}

# 🔴 UPDATED LOGIC: फक्त Crossover (पार करून वर क्लोज होणे) बघणार
def check_signal(prev, cur, piv):
    pc  = float(prev["close"])
    o   = float(cur["open"]);  hi = float(cur["high"])
    lo  = float(cur["low"]);   cl = float(cur["close"])

    is_green = cl > o
    is_red   = cl < o

    # BUY: मागची कँडल सपोर्टच्या खाली होती आणि आत्ताची वर क्लोज झाली
    if is_green:
        for name, s in piv.items():
            if "S" in name: # फक्त सपोर्टस बघायचे
                if pc <= s and cl > s:  # True Crossover
                    return "BUY", lo, cl, f"Crossover {name} @ {round(s,2)}"

    # SELL: मागची कँडल रेझिस्टन्सच्या वर होती आणि आत्ताची खाली क्लोज झाली
    if is_red:
        for name, r in piv.items():
            if "R" in name: # फक्त रेझिस्टन्स बघायचे
                if pc >= r and cl < r:  # True Crossunder
                    return "SELL", hi, cl, f"Crossunder {name} @ {round(r,2)}"
    return None

def apply_buffer(sl, side):
    if SL_BUFFER_PCT <= 0: return sl
    return sl*(1-SL_BUFFER_PCT/100) if side=="BUY" else sl*(1+SL_BUFFER_PCT/100)

# ============ MAIN ENGINE ============
def run_kk_signal_system():
    print(f"🚀 KK Signal System V2 | {SYMBOLS} | TF: {CANDLE_RESOLUTION} | Strict Crossover Mode", flush=True)
    send_telegram_message(f"🚀 <b>KK Signal System V2</b> Started | TF: {CANDLE_RESOLUTION}")

    pos, sl, last_bar = load_state()
    entry_map    = {s: None for s in SYMBOLS}
    pivots_cache = {}   
    last_day     = None

    while True:
        try:
            today = datetime.now(timezone.utc).date()

            if RESET_ON_NEW_DAY and last_day and today != last_day:
                for s in SYMBOLS:
                    pos[s], sl[s], entry_map[s] = 0, None, None
                last_bar = {}
                save_state(pos, sl, last_bar)
                print("🔁 New day → state reset", flush=True)
                send_telegram_message("🔁 New trading day — Pivots Updated & State Reset")
            last_day = today

            for sym in SYMBOLS:
                ds = today.isoformat()
                if not pivots_cache.get(sym) or pivots_cache[sym]["date"] != ds:
                    d = fetch_prev_daily_ohlc(sym)
                    if not d: continue
                    pivots_cache[sym] = {"date": ds, "pivots": calculate_pivots(d["high"], d["low"], d["close"])}
                piv = pivots_cache[sym]["pivots"]

                candles = fetch_recent_closed(sym)
                if len(candles) < 2: continue

                prev_bar, cur_bar = candles[-2], candles[-1]
                bar_time   = int(cur_bar["time"])
                
                live_price = fetch_live_price(sym) or float(cur_bar["close"])

                # SL हिट चेक (Live price)
                if pos[sym] != 0 and sl[sym] is not None:
                    hit = (pos[sym]==1 and live_price <= sl[sym]) or (pos[sym]==-1 and live_price >= sl[sym])
                    if hit:
                        side = "LONG" if pos[sym]==1 else "SHORT"
                        send_telegram_message(f"❌ <b>STOP LOSS HIT ({side})!</b>\nSymbol: <b>{sym}</b>\nSL: <code>{sl[sym]}</code>")
                        print(f"❌ SL HIT {sym} {side} @ {live_price}", flush=True)
                        pos[sym], sl[sym], entry_map[sym] = 0, None, None
                        save_state(pos, sl, last_bar)
                        continue

                if last_bar.get(sym) == bar_time:
                    status = "LONG" if pos[sym]==1 else ("SHORT" if pos[sym]==-1 else "NEUTRAL")
                    print(f"[{sym}] Live: {live_price} | {status} | E:{entry_map[sym]} SL:{sl[sym]}", flush=True)
                    continue
                
                last_bar[sym] = bar_time
                save_state(pos, sl, last_bar)
                
                sig = check_signal(prev_bar, cur_bar, piv)

                if sig:
                    typ, raw_sl, raw_entry, trigger_reason = sig
                    entry = round(raw_entry, 2)

                    if typ == "BUY" and pos[sym] in (0, -1):
                        stop = round(apply_buffer(raw_sl, "BUY"), 2)
                        risk = abs(entry - stop)
                        if risk > 0:
                            pos[sym], sl[sym], entry_map[sym] = 1, stop, entry
                            tg = [round(entry + risk*rr, 2) for rr in RR_TARGETS]
                            
                            print(f"✅ BUY {sym} @ {entry} | SL:{stop} | Reason: {trigger_reason}", flush=True)
                            send_telegram_message(
                                f"🟢 <b>BUY SIGNAL!</b>\nSymbol: <b>{sym}</b>\nStatus: <b>LONG</b>\n"
                                f"📌 <b>Trigger:</b> {trigger_reason}\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"📍 <b>Entry:</b> <code>{entry}</code>\n🛑 <b>Stop Loss:</b> <code>{stop}</code>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                + "\n".join(f"🎯 <b>Target 1:{rr}</b> ➜ <code>{t}</code>" for rr,t in zip(RR_TARGETS, tg)))
                            save_state(pos, sl, last_bar)

                    elif typ == "SELL" and pos[sym] in (0, 1):
                        stop = round(apply_buffer(raw_sl, "SELL"), 2)
                        risk = abs(stop - entry)
                        if risk > 0:
                            pos[sym], sl[sym], entry_map[sym] = -1, stop, entry
                            tg = [round(entry - risk*rr, 2) for rr in RR_TARGETS]
                            
                            print(f"✅ SELL {sym} @ {entry} | SL:{stop} | Reason: {trigger_reason}", flush=True)
                            send_telegram_message(
                                f"🔴 <b>SELL SIGNAL!</b>\nSymbol: <b>{sym}</b>\nStatus: <b>SHORT</b>\n"
                                f"📌 <b>Trigger:</b> {trigger_reason}\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                f"📍 <b>Entry:</b> <code>{entry}</code>\n🛑 <b>Stop Loss:</b> <code>{stop}</code>\n"
                                f"━━━━━━━━━━━━━━━━━━━━\n"
                                + "\n".join(f"🎯 <b>Target 1:{rr}</b> ➜ <code>{t}</code>" for rr,t in zip(RR_TARGETS, tg)))
                            save_state(pos, sl, last_bar)

                status = "LONG" if pos[sym]==1 else ("SHORT" if pos[sym]==-1 else "NEUTRAL")
                print(f"[{sym}] Live: {live_price} | {status} | E:{entry_map[sym]} SL:{sl[sym]}", flush=True)

            print("-"*40, flush=True)
            time.sleep(60)

        except Exception as e:
            print(f"⚠️ Critical Error: {e}", flush=True)
            time.sleep(10)

if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    run_kk_signal_system()
