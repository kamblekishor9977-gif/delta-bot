from datetime import datetime, timezone
from http.server import HTTPServer, BaseHTTPRequestHandler
import json
import os
import threading
import time
from delta_rest_client import DeltaRestClient
import requests

# ============ CONFIG ============
DATA_URL = 'https://api.india.delta.exchange'
EXEC_URL = 'https://testnet-api.delta.exchange'

# 🔴 नवीन टेस्टनेट API Key आणि Secret (स्क्रीनशॉटमधील)
API_KEY = 'gBLcvofr2VeLejVHcHAo4ovAA6mJQw'
API_SECRET = 'o8FZOopb4156MZFmxIftafndEmZoQB5aJ8G8bWghcPQHY41M9hoMuxunse8d'

TELEGRAM_BOT_TOKEN = '8895941463:AAF8I7ZgfDqcO8AlEdo_4JW8oup4JsnckPY'
TELEGRAM_CHAT_ID = '752964344'

SYMBOLS = ['BTCUSD']
RR_TARGETS = [1, 2, 3, 4, 5]

client = DeltaRestClient(
    base_url=EXEC_URL, api_key=API_KEY, api_secret=API_SECRET
)


class SimpleHandler(BaseHTTPRequestHandler):

  def do_GET(self):
    self.send_response(200)
    self.end_headers()
    self.wfile.write(
        b'KK Signal System V3 (Auto Execution Engine) is Active & Running!'
    )

  def log_message(self, format, *args):
    return


def run_web_server():
  port = int(os.environ.get('PORT', 10000))
  server = HTTPServer(('0.0.0.0', port), SimpleHandler)
  server.serve_forever()


def send_telegram_message(msg):
  url = f'https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage'
  p = {'chat_id': TELEGRAM_CHAT_ID, 'text': msg, 'parse_mode': 'HTML'}
  try:
    requests.post(url, json=p, timeout=10)
  except:
    pass


def get_render_ip():
  try:
    return requests.get('https://api.ipify.org').text
  except:
    return 'IP Not Found'


def execute_trade(symbol, side, entry_price, sl_price, tp_price, lot_size=1):
  try:
    product_id = 27 if symbol == 'BTCUSD' else None
    print(
        f'Placing {side} order for {symbol} (ID: {product_id})...', flush=True
    )

    params = {
        'product_id': product_id,
        'size': lot_size,
        'side': side.lower(),
        'order_type': 'market_order',
        'bracket_stop_loss_price': str(sl_price),
        'bracket_take_profit_price': str(tp_price),
        'bracket_stop_trigger_method': 'last_traded_price',
    }

    response = client.request('POST', '/v2/orders', params, auth=True)
    print(f'Order Response: {response}', flush=True)
    send_telegram_message(
        f'🚀 <b>AUTO TRADE EXECUTED!</b>\nSymbol: <b>{symbol}</b>\nSide:'
        f' <b>{side}</b> (Lot: {lot_size})\nEntry: {entry_price}\nSL:'
        f' {sl_price}\nTP: {tp_price}'
    )
  except Exception as e:
    error_msg = f'⚠️ Auto Execution Error: {e}'
    print(error_msg, flush=True)
    send_telegram_message(error_msg)


def test_connection():
  print('--- STARTING DIAGNOSTIC TEST ---', flush=True)
  try:
    balances = client.get_balances(auth=True)
    print(f'✅ Auth & Balance Check Success!', flush=True)
    send_telegram_message(
        f'✅ <b>API Connection Success (Testnet)!</b>\nRender IP:'
        f' {get_render_ip()}'
    )
    return True
  except Exception as e:
    print(f'❌ Auth Failed! Error: {e}', flush=True)
    send_telegram_message(f'❌ <b>API Auth Failed!</b>\nError: {e}')
    return False


if __name__ == '__main__':
  # 1. Web Server Start (Render Health Check sathi)
  threading.Thread(target=run_web_server, daemon=True).start()

  # 5 मिनिटे पूर्ण झाली की नाही याची खात्री करण्यासाठी थोडा वेळ थांबूया
  print(
      '⏳ Waiting 10 seconds for API key to become fully operational...',
      flush=True,
  )
  time.sleep(10)

  # 2. Connection Test
  if test_connection():
    try:
      res = requests.get(f'{DATA_URL}/v2/tickers/BTCUSD').json()
      live_price = float(res['result']['close'])
      print(
          f'🚀 KK Signal System V3 Active! Current Price: {live_price}',
          flush=True,
      )

      # Test Trade Execution
      side = 'BUY'
      entry = live_price
      stop = round(entry - 500, 2)
      risk = abs(entry - stop)
      target = round(entry + (risk * RR_TARGETS[0]), 2)

      print(
          f'TEST EXECUTION -> BUY @ {entry} | SL:{stop} | TP:{target}',
          flush=True,
      )
      execute_trade('BTCUSD', side, entry, stop, target, lot_size=1)

    except Exception as ex:
      print(f'⚠️ Market Data / Execution Loop Error: {ex}', flush=True)
  else:
    print('⚠️ Cannot place trade. Fix API Key permissions first.', flush=True)

  while True:
    time.sleep(60)
      
