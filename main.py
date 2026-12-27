import os, time, json, hmac, hashlib, threading, requests
from datetime import datetime, timezone
from http.server import HTTPServer, BaseHTTPRequestHandler

# ============ CONFIG ============
DATA_URL = "https://api.india.delta.exchange"        # candles + pivots (production data)
EXEC_URL = "https://api.india.delta.exchange"        # orders (LIVE account)

# All secrets come from Render Environment Variables
API_KEY            = os.environ.get("DELTA_API_KEY", "").strip()
API_SECRET         = os.environ.get("DELTA_API_SECRET", "").strip()
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID   = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

# Per-symbol settings
# lots     = total entry size
# tp_lots  = lots closed at the 1:1 target (remaining lots: manual exit)
# max_risk = skip trade if |price - SL| is bigger (in points)
# tf       = candle timeframe used for signals
SYMBOLS = {
    #"BTCUSD":  {"lots": 2, "tp_lots": 1, "max_risk": 300, "tf": "5m", "rr_tp": 1},
    "XAUTUSD": {"lots": 10, "tp_lots": 10, "max_risk": 10, "tf": "15m", "rr_tp": 2},
}

LOOKBACK_CANDLES   = 10
RR_TP              = 2        # TP = entry +/- (risk * RR_TP)
SL_BUFFER_PCT      = 0.0
MAX_SIGNAL_AGE_SEC = 150      # ignore a signal candle that closed too long ago
LOOP_SECONDS       = 10

# If SL distance (points) is ABOVE this value: trade only REDUCED_LOTS lot(s), SL only, NO TP (manual exit)
REDUCE_RISK_POINTS = 150
REDUCED_LOTS       = 1

# R-multiple alerts: first alert at this level, then every next whole level (no upper limit)
R_ALERT_START = 2

RES_SECONDS = {"1m":60,"3m":180,"5m":300,"15m":900,"30m":1800,
               "1h":3600,"2h":7200,"4h":14400,"6h":21600,"1d":86400}

def bar_seconds(symbol):
    return RES_SECONDS.get(SYMBOLS[symbol]["tf"], 300)

# ============ WEB SERVER ============
class SimpleHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers()
        self.wfile.write(b"KK Signal System V3 is Active & Running!")
    def log_message(self, *a): return

def run_web_server():
    port = int(os.environ.get("PORT", 10000))
    HTTPServer(('0.0.0.0', port), SimpleHandler).serve_forever()

# ============ TELEGRAM ============
def send_telegram_message(msg):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("Telegram not configured (env vars missing)", flush=True)
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    p = {"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "HTML"}
    for i in range(3):
        try:
            r = requests.post(url, json=p, timeout=15)
            if r.status_code == 200:
                return
            print(f"Telegram HTTP {r.status_code}: {r.text[:200]}", flush=True)
        except Exception as e:
            # only the error type is printed, because the message can contain the bot token in the URL
            print(f"Telegram error ({i+1}/3): {type(e).__name__}", flush=True)
        time.sleep(2)

def get_render_ip():
    try:
        return requests.get("https://api.ipify.org", timeout=10).text
    except Exception:
        return "IP Not Found"

# ============ DELTA PRIVATE API (live) ============
def auth_headers(method, path, query="", body=""):
    ts = str(int(time.time()))
    message = method + ts + path + query + body
    sig = hmac.new(API_SECRET.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()
    return {"api-key": API_KEY, "timestamp": ts, "signature": sig,
            "User-Agent": "python-rest-client", "Content-Type": "application/json"}

def api(method, path, query="", payload=None):
    body = json.dumps(payload) if payload is not None else ""
    headers = auth_headers(method, path, query, body)
    return requests.request(method, f"{EXEC_URL}{path}{query}",
                            data=body if body else None, headers=headers, timeout=(3, 27))

def get_product(symbol):
    r = requests.get(f"{EXEC_URL}/v2/products/{symbol}", timeout=(3, 27))
    r.raise_for_status()
    res = r.json()["result"]
    return int(res["id"]), float(res["tick_size"])

def round_to_tick(price, tick):
    return round(round(price / tick) * tick, 8)

def fetch_exec_price(symbol):
    """Live mark price (bracket SL triggers on mark price by default)."""
    try:
        r = requests.get(f"{EXEC_URL}/v2/tickers/{symbol}", timeout=10)
        if r.status_code == 200:
            res = r.json().get("result") or {}
            p = res.get("mark_price") or res.get("close")
            return float(p) if p else None
        print(f"[{symbol}] Ticker HTTP {r.status_code}: {r.text[:200]}", flush=True)
    except Exception as e:
        print(f"[{symbol}] Ticker error: {type(e).__name__}", flush=True)
    return None

def get_position(product_id):
    """Real-time position. Returns (size, entry_price) or None on API error."""
    try:
        r = api("GET", "/v2/positions", query=f"?product_id={product_id}")
        if r.status_code != 200:
            print(f"Position HTTP {r.status_code}: {r.text[:300]}", flush=True)
            return None
        res = r.json().get("result") or {}
        size = int(res.get("size") or 0)
        entry = float(res["entry_price"]) if res.get("entry_price") else None
        return size, entry
    except Exception as e:
        print(f"Position error: {type(e).__name__}", flush=True)
        return None

def get_position_open_date(product_id):
    """UTC date string (YYYY-MM-DD) when the position was created, or None."""
    try:
        r = api("GET", "/v2/positions/margined", query=f"?product_ids={product_id}")
        if r.status_code != 200:
            return None
        for p in r.json().get("result") or []:
            if int(p.get("product_id", 0)) == product_id and p.get("created_at"):
                return p["created_at"][:10]
    except Exception as e:
        print(f"Position date error: {type(e).__name__}", flush=True)
    return None

def get_stop_loss_price(product_id):
    """Reads the open stop-loss order from the exchange. Returns float or None."""
    try:
        r = api("GET", "/v2/orders", query=f"?product_ids={product_id}&states=open,pending&page_size=50")
        if r.status_code != 200:
            print(f"Open orders HTTP {r.status_code}: {r.text[:300]}", flush=True)
            return None
        for o in r.json().get("result") or []:
            if o.get("stop_order_type") == "stop_loss_order":
                p = o.get("stop_price") or o.get("bracket_stop_loss_price")
                if p:
                    return float(p)
    except Exception as e:
        print(f"Open orders error: {type(e).__name__}", flush=True)
    return None

def cancel_all_orders(product_id):
    try:
        payload = {"product_id": product_id, "cancel_limit_orders": "true",
                   "cancel_stop_orders": "true", "cancel_reduce_only_orders": "true"}
        r = api("DELETE", "/v2/orders/all", payload=payload)
        print(f"Cancel all orders: {r.status_code} {r.text[:200]}", flush=True)
    except Exception as e:
        print(f"Cancel orders error: {type(e).__name__}", flush=True)

def close_position(symbol, product_id, size):
    side = "sell" if size > 0 else "buy"
    payload = {"product_id": product_id, "size": abs(size), "side": side,
               "order_type": "market_order", "reduce_only": "true"}
    try:
        r = api("POST", "/v2/orders", payload=payload)
        if r.status_code == 200:
            print(f"[{symbol}] Position closed: {r.text[:200]}", flush=True)
            cancel_all_orders(product_id)
            return True
        print(f"[{symbol}] Close failed: {r.text}", flush=True)
        send_telegram_message(f"{symbol}: Close position FAILED!\n{r.text[:300]}")
    except Exception as e:
        print(f"[{symbol}] Close error: {type(e).__name__}", flush=True)
        send_telegram_message(f"{symbol}: Close position error: {type(e).__name__}")
    return False
# ============ DATA FETCH (production candles) ============
def fetch_candles(symbol, resolution, start_ts, end_ts):
    url = f"{DATA_URL}/v2/history/candles"
    params = {"resolution": resolution, "symbol": symbol, "start": start_ts, "end": end_ts}
    try:
        r = requests.get(url, params=params, timeout=15)
        if r.status_code == 200:
            data = r.json().get("result", []) or []
            data.sort(key=lambda x: int(x["time"]))
            return data
        print(f"[{symbol}] Candles HTTP {r.status_code}: {r.text[:200]}", flush=True)
    except Exception as e:
        print(f"[{symbol}] Candles error: {type(e).__name__}", flush=True)
    return []

def fetch_prev_daily_ohlc(symbol):
    now_utc = datetime.now(timezone.utc)
    start_of_today = int(now_utc.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    start = start_of_today - (10 * 86400)
    end = int(time.time())
    c = fetch_candles(symbol, "1d", start, end)
    closed_candles = [x for x in c if int(x["time"]) < start_of_today]
    if len(closed_candles) >= 1:
        p = closed_candles[-1]
        ohlc = {"high": float(p["high"]), "low": float(p["low"]), "close": float(p["close"])}
        print(f"[{symbol}] Prev Day OHLC: {ohlc}", flush=True)
        return ohlc
    return None

def fetch_recent_closed(symbol):
    tf = SYMBOLS[symbol]["tf"]
    bar_s = bar_seconds(symbol)
    end = int(time.time())
    start = end - (LOOKBACK_CANDLES * bar_s * 2)
    now = int(time.time())
    candles = fetch_candles(symbol, tf, start, end)
    return [c for c in candles if int(c["time"]) + bar_s <= now]

# ============ PIVOT LOGIC ============
def calculate_pivots(h, l, c):
    p_std  = (h + l + c) / 3.0
    r1_std = (2 * p_std) - l
    s1_std = (2 * p_std) - h
    r2_std = p_std + (h - l)
    s2_std = p_std - (h - l)
    r3_std = h + 2 * (p_std - l)
    s3_std = l - 2 * (h - p_std)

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

# ============ SIGNAL LOGIC (unchanged) ============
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

    if is_green and cross_support:
        return "BUY", lo, cl, "Green Candle + Crossover Support"
    if is_red and cross_resist:
        return "SELL", hi, cl, "Red Candle + Crossunder Resistance"
    return None

def apply_buffer(sl, side):
    if SL_BUFFER_PCT <= 0: return sl
    return sl*(1-SL_BUFFER_PCT/100) if side=="BUY" else sl*(1+SL_BUFFER_PCT/100)

# ============ ORDER EXECUTION ============
def execute_signal(symbol, product_id, tick, typ, raw_sl, reason):
    """Returns {"risk": 1R in points} if the position was opened and visible, else None."""
    cfg = SYMBOLS[symbol]
    total_lots = cfg["lots"]
    tp_lots    = cfg["tp_lots"]
    max_risk   = cfg["max_risk"]

    price = fetch_exec_price(symbol)
    if price is None:
        send_telegram_message(f"{symbol}: Signal {typ} skipped: live price not available.")
        return None

    stop = round_to_tick(apply_buffer(raw_sl, typ), tick)
    risk = (price - stop) if typ == "BUY" else (stop - price)

    if risk <= 0:
        send_telegram_message(f"{symbol}: {typ} signal skipped: SL {stop} is on the wrong side of price {price}.")
        print(f"[{symbol}] Skipped: SL {stop} wrong side of {price}", flush=True)
        return None
    if risk > max_risk:
        send_telegram_message(f"{symbol}: {typ} signal - NO TRADE: risk {round(risk,2)} points is above {max_risk}.\n"
                              f"Price: {price} | SL: {stop}")
        print(f"[{symbol}] No trade: risk {risk} > {max_risk}", flush=True)
        return None

    # High risk: only REDUCED_LOTS lot(s), SL only, NO TP (manual exit)
    if risk > REDUCE_RISK_POINTS:
        total_lots = min(total_lots, REDUCED_LOTS)
        tp_lots    = 0
        print(f"[{symbol}] Risk {round(risk,2)} > {REDUCE_RISK_POINTS} -> {total_lots} lot(s), SL only, no TP", flush=True)

    side = typ.lower()
    payload = {"product_id": product_id, "size": total_lots, "side": side,
               "order_type": "market_order", "bracket_stop_loss_price": str(stop)}
    print(f"[{symbol}] Placing {typ} {total_lots} lots | price~{price} | SL {stop}", flush=True)
    try:
        r = api("POST", "/v2/orders", payload=payload)
    except Exception as e:
        # The order may have reached the exchange. Do NOT retry; the next loop checks the position.
        print(f"[{symbol}] Entry order error: {type(e).__name__}", flush=True)
        send_telegram_message(f"{symbol}: Entry order network error ({type(e).__name__}). Check positions on exchange.")
        return None
    if r.status_code != 200:
        print(f"[{symbol}] Entry Failed: {r.text}", flush=True)
        send_telegram_message(f"{symbol}: Entry order FAILED!\n{r.text[:300]}")
        return None
    print(f"[{symbol}] Entry Success: {r.text[:300]}", flush=True)

    time.sleep(3)
    pos = get_position(product_id)
    if not pos or pos[0] == 0 or not pos[1]:
        send_telegram_message(f"{symbol}: {typ} order sent but position not visible yet. Check the exchange manually.")
        return None
    size, fill = pos
    rr = cfg.get("rr_tp", RR_TP)
    tp_text = "none"
    if tp_lots > 0:
        real_risk = abs(fill - stop)
        tp_price = round_to_tick(fill + real_risk * rr if typ == "BUY" else fill - real_risk * rr, tick)
        tp_text = f"{tp_price}"
        tp_payload = {"product_id": product_id, "size": tp_lots, "side": "sell" if typ == "BUY" else "buy",
                      "order_type": "limit_order", "limit_price": str(tp_price),
                      "reduce_only": "true", "time_in_force": "gtc"}
        try:
            tr = api("POST", "/v2/orders", payload=tp_payload)
            if tr.status_code != 200:
                print(f"[{symbol}] TP order failed: {tr.text}", flush=True)
                send_telegram_message(f"{symbol}: TP order FAILED (position still has SL)!\n{tr.text[:300]}")
                tp_text = "FAILED"
        except Exception as e:
            print(f"[{symbol}] TP order error: {type(e).__name__}", flush=True)
            send_telegram_message(f"{symbol}: TP order error ({type(e).__name__}). Position has SL only.")
            tp_text = "ERROR"

    manual_lots = total_lots - tp_lots
    icon = "🟢" if typ == "BUY" else "🔴"
    if tp_lots > 0:
        tp_line = f"🎯 <b>TP {tp_lots} lot (1:{rr}):</b> <code>{tp_text}</code>\n"
        manual_line = f"✋ <b>Remaining {manual_lots} lot(s):</b> no TP, exit manually"
    else:
        tp_line = f"🎯 <b>TP:</b> none (SL distance above {REDUCE_RISK_POINTS} points)\n"
        manual_line = f"✋ <b>{manual_lots} lot(s):</b> only SL active, exit manually"
    send_telegram_message(
        f"{icon} <b>{typ} EXECUTED (LIVE)</b>\nSymbol: <b>{symbol}</b> | TF: {cfg['tf']}\n"
        f"📌 <b>Trigger:</b> {reason}\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"📍 <b>Entry:</b> <code>{fill}</code> | Size: {size}\n"
        f"🛑 <b>Stop Loss:</b> <code>{stop}</code>\n"
        f"{tp_line}"
        f"{manual_line}")
    return {"risk": abs(fill - stop)}

# ============ R-MULTIPLE ALERTS ============
def reset_r_state(st):
    st["r_unit"] = None
    st["max_r_alerted"] = 0
    st["r_fail_count"] = 0
    st["r_warned"] = False

def check_r_alerts(symbol, st, product_id, size, entry_price):
    """Telegram alert once per whole R level (2R, 3R, 4R ...). No upper limit. Alert only, no orders."""
    for k, v in (("r_unit", None), ("max_r_alerted", 0), ("r_fail_count", 0), ("r_warned", False)):
        st.setdefault(k, v)
    if not entry_price:
        return
    if st["r_unit"] is None:
        sl = get_stop_loss_price(product_id)
        if sl is None:
            st["r_fail_count"] += 1
            if st["r_fail_count"] >= 3 and not st["r_warned"]:
                st["r_warned"] = True
                send_telegram_message(f"{symbol}: SL order not found, R alerts off for this position.")
            return
        unit = abs(entry_price - sl)
        if unit <= 0:
            return
        st["r_unit"] = unit

    price = fetch_exec_price(symbol)
    if price is None:
        return
    move = (price - entry_price) if size > 0 else (entry_price - price)
    level = int(move / st["r_unit"])
    if level >= R_ALERT_START and level > st["max_r_alerted"]:
        st["max_r_alerted"] = level
        side_txt = "LONG" if size > 0 else "SHORT"
        send_telegram_message(
            f"🚀 <b>{symbol} {side_txt} reached {level}R</b>\n"
            f"Mark price: <code>{price}</code>\n"
            f"Entry: <code>{entry_price}</code> | 1R = {round(st['r_unit'], 2)} points\n"
            f"Position still open. Exit manually when you want.")

# ============ MAIN ENGINE ============
def init_exchange():
    """Returns dict: symbol -> state. Symbols not found on the exchange are skipped."""
    warned = False
    while True:
        try:
            if not API_KEY or not API_SECRET:
                print("DELTA_API_KEY / DELTA_API_SECRET missing in environment", flush=True)
            else:
                r = api("GET", "/v2/wallet/balances")
                if r.status_code == 200:
                    states = {}
                    skipped = []
                    for sym in SYMBOLS:
                        try:
                            product_id, tick = get_product(sym)
                            states[sym] = {"product_id": product_id, "tick": tick,
                                           "last_bar": None, "was_in_position": False,
                                           "pivots_date": None, "pivots": None,
                                           "r_unit": None, "max_r_alerted": 0,
                                           "r_fail_count": 0, "r_warned": False}
                            print(f"Auth OK | {sym} product_id={product_id} tick={tick}", flush=True)
                        except requests.HTTPError as he:
                            code = he.response.status_code if he.response is not None else None
                            if code in (400, 404):
                                skipped.append(sym)
                                print(f"{sym} not found on exchange -> skipped", flush=True)
                            else:
                                raise
                    if states:
                        lines = "\n".join(f"{s} ID: {st['product_id']} | TF: {SYMBOLS[s]['tf']}" for s, st in states.items())
                        msg = f"<b>API Connected (LIVE)</b>\n{lines}\nRender IP: {get_render_ip()}"
                        if skipped:
                            msg += f"\nSkipped (symbol not found): {', '.join(skipped)}"
                        send_telegram_message(msg)
                        return states
                    print("No tradable symbols found", flush=True)
                else:
                    print(f"Auth Failed: {r.text}", flush=True)
                    if not warned:
                        send_telegram_message(f"Auth Failed!\n{r.text[:300]}\nRender IP: {get_render_ip()}")
                        warned = True
        except Exception as e:
            print(f"Init error: {type(e).__name__}", flush=True)
        time.sleep(60)

def process_symbol(symbol, st, ds):
    cfg = SYMBOLS[symbol]
    product_id = st["product_id"]
    tick = st["tick"]
    bar_s = bar_seconds(symbol)

    # New day: fetch pivots and send Standard + Fibonacci levels to Telegram
    if st["pivots_date"] != ds:
        d = fetch_prev_daily_ohlc(symbol)
        if not d:
            return
        st["pivots"] = calculate_pivots(d["high"], d["low"], d["close"])
        st["pivots_date"] = ds
        send_pivot_levels(symbol, st["pivots"], d)
    piv = st["pivots"]

    # Position = source of truth (exchange)
    pos = get_position(product_id)
    if pos is None:
        return
    size, entry_price = pos

    if size != 0:
        st["was_in_position"] = True
        status = "LONG" if size > 0 else "SHORT"
        print(f"[{symbol}] {status} size {size} @ {entry_price} (no new trade while position is open)", flush=True)
        try:
            check_r_alerts(symbol, st, product_id, size, entry_price)
        except Exception as e:
            print(f"[{symbol}] R alert error: {type(e).__name__}", flush=True)
        return

    # Flat now: forget R state so the next position starts fresh
    reset_r_state(st)
    if st["was_in_position"]:
        cancel_all_orders(product_id)
        send_telegram_message(f"✅ <b>Position closed</b> on {symbol}. Leftover orders cancelled. Waiting for next signal.")
        st["was_in_position"] = False

    candles = fetch_recent_closed(symbol)
    if len(candles) < 2:
        return

    prev_bar, cur_bar = candles[-2], candles[-1]
    bar_time = int(cur_bar["time"])

    if st["last_bar"] == bar_time:
        print(f"[{symbol}] NEUTRAL (waiting for new {cfg['tf']} candle)", flush=True)
        return
    st["last_bar"] = bar_time

    age = int(time.time()) - (bar_time + bar_s)
    if age > MAX_SIGNAL_AGE_SEC:
        print(f"[{symbol}] Candle is {age}s old -> not trading on stale candle", flush=True)
        return

    sig = check_signal(prev_bar, cur_bar, piv)
    if sig:
        typ, raw_sl, raw_entry, reason = sig
        print(f"[{symbol}] Signal {typ} | raw SL {raw_sl} | {reason}", flush=True)
        res = execute_signal(symbol, product_id, tick, typ, raw_sl, reason)
        if res:
            st["r_unit"] = res["risk"]
            st["max_r_alerted"] = 0
    else:
        print(f"[{symbol}] No signal on candle {bar_time}", flush=True)

def run_kk_signal_system():
    tf_text = ", ".join(f"{s} {c['tf']}" for s, c in SYMBOLS.items())
    print(f"KK Signal System V3 | {tf_text}", flush=True)
    send_telegram_message(f"<b>KK Signal System V3</b> Started | LIVE auto-trading\n{tf_text}")

    states = init_exchange()

    while True:
        try:
            now_utc = datetime.now(timezone.utc)
            ds = now_utc.date().isoformat()

            # Weekend: bot fully off
            if now_utc.weekday() >= 5:
                print("WEEKEND OFF (bot idle)", flush=True)
                time.sleep(LOOP_SECONDS)
                continue

            for symbol, st in states.items():
                try:
                    process_symbol(symbol, st, ds)
                except Exception as e:
                    print(f"[{symbol}] Error: {type(e).__name__}: {e}", flush=True)

            print("-" * 40, flush=True)
            time.sleep(LOOP_SECONDS)

        except Exception as e:
            print(f"Critical Error: {type(e).__name__}: {e}", flush=True)
            time.sleep(10)

if __name__ == "__main__":
    threading.Thread(target=run_web_server, daemon=True).start()
    run_kk_signal_system()

# ===== END OF FILE =====
