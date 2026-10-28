import os, time, json, requests, threading
from datetime import datetime, timezone
from http.server import HTTPServer, BaseHTTPRequestHandler

# ============ CONFIG ============
# Delta India API (तुझ्या ॲपशी मॅच होण्यासाठी)
BASE_URL = "https://api.india.delta.exchange" 
TELEGRAM_BOT_TOKEN = "8895941463:AAF8I7ZgfDqcO8AlEdo_4JW8oup4JsnckPY"
TELEGRAM_CHAT_ID   = "752964344"
STATE_FILE         = "trade_state.json"

# Delta India Perpetual Symbols
SYMBOLS            = ["BTCUSD", "ETHUSD"] 
CANDLE_RESOLUTION  = "1m"      # 5-Minute Timeframe
LOOKBACK_CANDLES   = 10
RR_TARGETS         = [1, 2, 3, 4, 5]
SL_BUFFER_PCT      = 0.0       # 0 = SL on Bar Low/High 
RESET_ON_NEW_DAY   = True      

RES_SECONDS = {"1m":60,"3m":180,"5m":300,"15m":900,"30m":1800,
               "1h":3600,"2h":7200,"4h":14400,"6h":21600,"1d":86400}
BAR_SECONDS = RES_SECONDS.get(CANDLE_RESOLUTION, 300)

# ============ WEB SERVER (For Render) ============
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
                        {s: d.get("sl",{}).get(s)    for s in SYMBOLS})
        except: pass
    return {s:0 for s in SYMBOLS}, {s:None for s in SYMBOLS}

def save_state(pos, sl):
    try:
        with open(STATE_FILE,"w") as f: json.dump({"pos":pos,"sl":sl}, f)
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
    params = {
        "resolution": resolution,
        "symbol": symbol,
        "start": start_ts,
        "end": end_ts,
        "limit": limit
    }
    try:
        r = requests.get(url, params=params, timeout=15)
        if r.status_code == 200:
            data = r.json()
            return data.get("result", []) or []
        else:
            print(f"API Error {symbol}: {r.status_code} - {r.text[:100]}", flush=True)
            return []
    except Exception as e:
        print(f"Candle Fetch Error ({symbol} {resolution}): {e}", flush=True)
    return []

# 🔴 NEW: LIVE PRICE FETCH (ॲपसारखी लाईव्ह किंमत मिळवण्यासाठी)
def fetch_live_price(symbol):
    url = f"{BASE_URL}/v2/tickers/{symbol}"
    try:
        r = requests.get(url, timeout=10)
        if r.status_code == 200:
            data = r.json()
            if data.get("success") and data.get("result"):
                return float(data["result"]["close"]) 
    except Exception:
        pass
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

    return {"p_std":p_std,"r1_std":r1_std,"s1_std":s1_std,
            "r2_std":r2_std,"s2_std":s2_std,"r3_std":r3_std,"s3_std":s3_std,
            "p_fib":p_fib,"r1_fib":r1_fib,"s1_fib":s1_fib,
            "r2_fib":r2_fib,"s2_fib":s2_fib,"r3_fib":r3_fib,"s3_fib":s3_fib}

# ============ SIGNAL LOGIC ============
def check_signal(prev, cur, piv):
    pc  = float(prev["close"])
    o   = float(cur["open"]);  hi = float(cur["high"])
    lo  = float(cur["low"]);   cl = float(cur["close"])

    is_green = cl > o
    is_red   = cl < o

    supports    = [piv["s1_fib"],piv["s2_fib"],piv["s3_fib"],
                   piv["s1_std"],piv["s2_std"],piv["s3_std"]]
    resistances = [piv["r1_fib"],piv["r2_fib"],piv["r3_fib"],
                   piv["r1_std"],piv["r2_std"],piv["r3_std"]]

    near_support = any((pc <= s and cl > s) or (lo <= s and cl > s) for s in supports)
    near_resist  = any((pc >= r and cl < r) or (hi >= r and cl < r) for r in resistances)

    if is_green and near_support: return "BUY",  lo, cl
    if is_red   and near_resist:  return "SELL", hi, cl
    return None

def apply_buffer(sl, side):
    if SL_BUFFER_PCT <= 0: return sl
    return sl*(1-SL_BUFFER_PCT/100) if side=="BUY" else sl*(1+SL_BUFFER_PCT/100)

# ============ MAIN ENGINE ============
def run_kk_signal_system():
    print(f"🚀 KK Signal System V2 | {SYMBOLS} | TF: {CANDLE_RESOLUTION} | India API", flush=True)
    send_telegram_message(f"🚀 <b>KK Signal System V2</b> Started | TF: {CANDLE_RESOLUTION}")

    pos, sl = load_state()
    entry_map    = {s: None for s in SYMBOLS}
    pivots_cache = {}   
    last_bar     = {}   
    last_day     = None

    while True:
        try:
            today = datetime.now(timezone.utc).date()

            # New Day Reset
            if RESET_ON_NEW_DAY and last_day and today != last_day:
                for s in SYMBOLS:
                    pos[s], sl[s], entry_map[s] = 0, None, None
                save_state(pos, sl)
                print("🔁 New day → state reset", flush=True)
                send_telegram_message("🔁 New trading day — state reset")
            last_day = today

            for sym in SYMBOLS:
                # Get Pivots (Cache per day)
                ds = today.isoformat()
                if not pivots_cache.get(sym) or pivots_cache[sym]["date"] != ds:
                    d = fetch_prev_daily_ohlc(sym)
                    if not d:
                        print(f"[{sym}] No daily data (Check API or Symbol)", flush=True); 
                        continue
                    pivots_cache[sym] = {"date": ds, "pivots": calculate_pivots(d["high"], d["low"], d["close"])}
                piv = pivots_cache[sym]["pivots"]

                # Get Recent Candles
                candles = fetch_recent_closed(sym)
                if len(candles) < 2:
                    print(f"[{sym}] Not enough candles", flush=True); 
                    continue

                prev_bar, cur_bar = candles[-2], candles[-1]
                bar_time   = int(cur_bar["time"])
                
                # 🔴 LIVE PRICE UPDATE: कँडलच्या क्लोज ऐवजी लाईव्ह प्राईस घेतली आहे
                live_price = fetch_live_price(sym) or float(cur_bar["close"])

                # Check SL Hit intrabar
                if pos[sym] != 0 and sl[sym] is not None:
                    lo_b, hi_b = float(cur_bar["low"]), float(cur_bar["high"])
                    hit = (pos[sym]==1 and lo_b<=sl[sym]) or (pos[sym]==-1 and hi_b>=sl[sym])
                    if hit:
                        side = "LONG" if pos[sym]==1 else "SHORT"
                        send_telegram_message(
                            f"❌ <b>STOP LOSS HIT ({side})!</b>\n"
                            f"Symbol: <b>{sym}</b>\n"
                            f"SL: <code>{sl[sym]}</code>\n"
                            f"Trigger Price: <code>{lo_b if pos[sym]==1 else hi_b}</code>")
                        print(f"❌ SL HIT {sym} {side} @ {sl[sym]}", flush=True)
                        pos[sym], sl[sym], entry_map[sym] = 0, None, None
                        save_state(pos, sl)
                        continue

                # Process only once per closed bar
                if last_bar.get(sym) == bar_time:
                    status = "LONG" if pos[sym]==1 else ("SHORT" if pos[sym]==-1 else "NEUTRAL")
                    print(f"[{sym}] Live Price: {live_price} | {status} | E:{entry_map[sym]} SL:{sl[sym]}", flush=True)
                    continue
                last_bar[sym] = bar_time

                # Check for Signal
                sig = check_signal(prev_bar, cur_bar, piv)

                if sig:
                    typ, raw_sl, raw_entry = sig
                    entry = round(raw_entry, 2)

                    if typ == "BUY" and pos[sym] in (0, -1):
                        stop = round(apply_buffer(raw_sl, "BUY"), 2)
                        risk = abs(entry - stop)
                        if risk > 0:
                            pos[sym], sl[sym], entry_map[sym] = 1, stop, entry
                            tg = [round(entry + risk*rr, 2) for rr in RR_TARGETS]
                            send_telegram_message(
                                f"🟢 <b>BUY SIGNAL!</b>\nSymbol: <b>{sym}</b>\n"
                                f"Status: <b>LONG</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                f"📍 <b>Entry:</b> <code>{entry}</code>\n"
                                f"🛑 <b>Stop Loss:</b> <code>{stop}</code>\n━━━━━━━━━━━━━━━━━━━━\n"
                                + "\n".join(f"🎯 <b>Target 1:{rr}</b> ➜ <code>{t}</code>"
                                            for rr,t in zip(RR_TARGETS, tg)))
                            print(f"✅ BUY {sym} @ {entry} | SL:{stop}", flush=True)
                            save_state(pos, sl)

                    elif typ == "SELL" and pos[sym] in (0, 1):
                        stop = round(apply_buffer(raw_sl, "SELL"), 2)
                        risk = abs(stop - entry)
                        if risk > 0:
                            pos[sym], sl[sym], entry_map[sym] = -1, stop, entry
                            tg = [round(entry - risk*rr, 2) for rr in RR_TARGETS]
                            send_telegram_message(
                                f"🔴 <b>SELL SIGNAL!</b>\nSymbol: <b>{sym}</b>\n"
                                f"Status: <b>SHORT</b>\n━━━━━━━━━━━━━━━━━━━━\n"
                                f"📍 <b>Entry:</b> <code>{entry}</code>\n"
                                f"🛑 <b>Stop Loss:</b> <code>{stop}</code>\n━━━━━━━━━━━━━━━━━━━━\n"
                                + "\n".join(f"🎯 <b>Target 1:{rr}</b> ➜ <code>{t}</code>"
                                            for rr,t in zip(RR_TARGETS, tg)))
                            print(f"✅ SELL {sym} @ {entry} | SL:{stop}", flush=True)
                            save_state(pos, sl)

                status = "LONG" if pos[sym]==1 else ("SHORT" if pos[sym]==-1 else "NEUTRAL")
                print(f"[{sym}] Live Price: {live_price} | {status} | E:{entry_map[sym]} SL:{sl[sym]}", flush=True)

            print("-"*40, flush=True)
            # Sleep till the next 5-minute candle closes + 3 seconds buffer
            time.sleep(BAR_SECONDS - (time.time() % BAR_SECONDS) + 3)

        except Exception as e:
            print(f"⚠️ Critical Error: {e}", flush=True)
            time.sleep(10)

if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    run_kk_signal_system()
