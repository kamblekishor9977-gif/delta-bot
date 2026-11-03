import os
import time
import json
import hmac
import hashlib
import threading
import requests
from http.server import HTTPServer, BaseHTTPRequestHandler

# ============ CONFIG ============
# Testnet (Demo account) base URL - API key must be created at demo.delta.exchange
BASE_URL = "https://cdn-ind.testnet.deltaex.org"

# Secrets are read from Render Environment Variables (never hardcode them)
API_KEY = os.environ.get("DELTA_API_KEY", "").strip()
API_SECRET = os.environ.get("DELTA_API_SECRET", "").strip()
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

SYMBOL = "BTCUSD"
RR_TARGETS = [1, 2, 3, 4, 5]
SL_POINTS = 500
LOT_SIZE = 1  # 1 lot = 0.001 BTC for BTCUSD


def send_telegram_message(msg):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "HTML"}
    try:
        requests.post(url, json=payload, timeout=10)
    except requests.RequestException as e:
        print(f"Telegram error: {e}", flush=True)


def get_render_ip():
    try:
        return requests.get("https://api.ipify.org", timeout=10).text
    except requests.RequestException:
        return "IP Not Found"


def generate_signature(secret, method, path, query_string="", body=""):
    timestamp = str(int(time.time()))
    message = method + timestamp + path + query_string + body
    signature = hmac.new(
        secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return timestamp, signature


def auth_headers(method, path, query_string="", body=""):
    timestamp, signature = generate_signature(API_SECRET, method, path, query_string, body)
    return {
        "api-key": API_KEY,
        "timestamp": timestamp,
        "signature": signature,
        "User-Agent": "python-rest-client",
        "Content-Type": "application/json",
    }


def test_connection():
    """Uses a PRIVATE endpoint so the API key is really verified."""
    print("--- STARTING DIAGNOSTIC TEST ---", flush=True)
    if not API_KEY or not API_SECRET:
        msg = "DELTA_API_KEY / DELTA_API_SECRET not set in environment variables."
        print(msg, flush=True)
        send_telegram_message(f"Auth Error: {msg}")
        return False
    try:
        path = "/v2/wallet/balances"
        response = requests.get(
            f"{BASE_URL}{path}", headers=auth_headers("GET", path), timeout=(3, 27)
        )
        if response.status_code == 200:
            print("Auth Success!", flush=True)
            send_telegram_message(
                f"<b>API Connection Success (Testnet)</b>\nRender IP: {get_render_ip()}"
            )
            return True
        print(f"Auth Failed: {response.text}", flush=True)
        send_telegram_message(
            f"Auth Failed!\n{response.text}\nRender IP: {get_render_ip()}"
        )
        return False
    except requests.RequestException as e:
        print(f"Auth Error: {e}", flush=True)
        send_telegram_message(f"Auth Error: {e}")
        return False


def get_product(symbol):
    """Fetch product id and tick size from the testnet itself."""
    response = requests.get(f"{BASE_URL}/v2/products/{symbol}", timeout=(3, 27))
    response.raise_for_status()
    result = response.json()["result"]
    return int(result["id"]), float(result["tick_size"])


def get_live_price(symbol):
    """Fetch price from the same (testnet) environment where orders are placed."""
    response = requests.get(f"{BASE_URL}/v2/tickers/{symbol}", timeout=(3, 27))
    response.raise_for_status()
    return float(response.json()["result"]["close"])


def round_to_tick(price, tick_size):
    return round(round(price / tick_size) * tick_size, 8)


def execute_trade(product_id, symbol, side, sl_price, tp_price, lot_size=1):
    try:
        print(f"Placing {side} order for {symbol} (ID: {product_id})...", flush=True)
        payload = {
            "product_id": product_id,
            "size": lot_size,
            "side": side.lower(),
            "order_type": "market_order",
            "bracket_stop_loss_price": str(sl_price),
            "bracket_take_profit_price": str(tp_price),
        }
        body_str = json.dumps(payload)
        path = "/v2/orders"
        response = requests.post(
            f"{BASE_URL}{path}",
            data=body_str,
            headers=auth_headers("POST", path, "", body_str),
            timeout=(3, 27),
        )
        if response.status_code == 200:
            print(f"Order Success: {response.json()}", flush=True)
            send_telegram_message(
                f"<b>Auto Executed (Testnet)</b>\n{symbol} {side} (Lot: {lot_size})\n"
                f"SL: {sl_price} | TP: {tp_price}"
            )
        else:
            print(f"Order Failed: {response.text}", flush=True)
            send_telegram_message(f"Order Failed!\n{response.text}")
    except requests.RequestException as e:
        # If a trading request may have reached the server, check open orders/positions
        # before retrying, to avoid duplicate orders.
        print(f"Auto Execution Error: {e}", flush=True)
        send_telegram_message(f"Auto Execution Error: {e}")


def run_test_trade():
    if not test_connection():
        print("Cannot place trade. Fix API Key/IP first.", flush=True)
        return
    try:
        product_id, tick_size = get_product(SYMBOL)
        entry = get_live_price(SYMBOL)
    except (requests.RequestException, KeyError, ValueError) as e:
        print(f"Market data error: {e}", flush=True)
        send_telegram_message(f"Market data error: {e}")
        return

    print(f"FORCE TEST TRADE! Current Price: {entry}", flush=True)
    side = "BUY"
    stop = round_to_tick(entry - SL_POINTS, tick_size)
    risk = abs(entry - stop)
    targets = [round_to_tick(entry + risk * rr, tick_size) for rr in RR_TARGETS]

    print(f"TEST BUY @ {entry} | SL:{stop} | Target 1: {targets[0]}", flush=True)
    execute_trade(product_id, SYMBOL, side, stop, targets[0], lot_size=LOT_SIZE)
    time.sleep(2)
    execute_trade(product_id, SYMBOL, side, stop, targets[1], lot_size=LOT_SIZE)


if __name__ == "__main__":
    # Trading logic runs in a background thread
    threading.Thread(target=run_test_trade, daemon=True).start()

    # Web server runs in the MAIN thread so the process stays alive on Render
    port = int(os.environ.get("PORT", 10000))
    HTTPServer(("0.0.0.0", port), BaseHTTPRequestHandler).serve_forever()
    
