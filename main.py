from datetime import datetime, timedelta
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import requests


class SimpleHandler(BaseHTTPRequestHandler):

  def do_GET(self):
    self.send_response(200)
    self.end_headers()
    self.wfile.write(
        b'KK Signal System V2 (4-Level Pivots Engine) is Active & Running!'
    )

  def log_message(self, format, *args):
    return


def run_web_server():
  port = int(os.environ.get('PORT', 10000))
  server = HTTPServer(('0.0.0.0', port), SimpleHandler)
  server.serve_forever()


BASE_URL = 'https://api.delta.exchange'

# Telegram Bot Credentials
TELEGRAM_BOT_TOKEN = '8895941463:AAF8I7ZgfDqcO8AlEdo_4JW8oup4JsnckPY'
TELEGRAM_CHAT_ID = '752964344'


def send_telegram_message(message):
  """Sends push notification to user's Telegram"""
  url = f'https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage'
  payload = {'chat_id': TELEGRAM_CHAT_ID, 'text': message, 'parse_mode': 'HTML'}
  for attempt in range(3):
    try:
      res = requests.post(url, json=payload, timeout=15)
      if res.status_code == 200:
        break
    except Exception as e:
      print(f'⚠️ Telegram Alert Retry ({attempt+1}/3): {e}', flush=True)
      time.sleep(2)


def fetch_live_price():
  timestamp = int(time.time())
  url = f'{BASE_URL}/v2/tickers?t={timestamp}'
  headers = {
      'User-Agent': 'Mozilla/5.0',
      'Accept': 'application/json',
      'Cache-Control': 'no-cache',
  }
  try:
    res = requests.get(url, headers=headers, timeout=10)
    if res.status_code == 200:
      data = res.json()
      if data.get('success') and data.get('result'):
        for ticker in data['result']:
          sym = ticker.get('symbol', '')
          if sym in ['BTC-USDT', 'BTC_USDT'] or (
              'BTC' in sym and 'USDT' in sym
          ):
            price = (
                ticker.get('ltp')
                or ticker.get('mark_price')
                or ticker.get('close')
            )
            if price and float(price) > 50000:
              return float(price), sym
  except Exception as e:
    print(f'⚠️ Live Price Fetch Exception: {e}', flush=True)
  return None, 'BTC-USDT'


def calculate_pivots(high_d, low_d, close_d):
  # Standard Pivots (Up to R4 / S4)
  p_std = (high_d + low_d + close_d) / 3.0
  r1_std = (2 * p_std) - low_d
  s1_std = (2 * p_std) - high_d
  r2_std = p_std + (high_d - low_d)
  s2_std = p_std - (high_d - low_d)
  r3_std = high_d + 2 * (p_std - low_d)
  s3_std = high_d - 2 * (high_d - low_d)
  r4_std = r3_std + (high_d - low_d)
  s4_std = s3_std - (high_d - low_d)

  # Fibonacci Pivots (Up to R4 / S4)
  rng = high_d - low_d
  p_fib = p_std
  r1_fib = p_fib + (rng * 0.382)
  s1_fib = p_fib - (rng * 0.382)
  r2_fib = p_fib + (rng * 0.618)
  s2_fib = p_fib - (rng * 0.618)
  r3_fib = p_fib + (rng * 1.000)
  s3_fib = p_fib - (rng * 1.000)
  r4_fib = p_fib + (rng * 1.272)
  s4_fib = p_fib - (rng * 1.272)

  return {
      'pivot': p_std,
      'supports': [s1_fib, s2_fib, s3_fib, s4_fib, s1_std, s2_std, s3_std, s4_std],
      'resistances': [
          r1_fib,
          r2_fib,
          r3_fib,
          r4_fib,
          r1_std,
          r2_std,
          r3_std,
          r4_std,
      ],
  }


def run_kk_signal_system():
  print('🚀 KK Signal System V2 (4-Level Pivots Engine) - Active!', flush=True)
  send_telegram_message(
      '🚀 <b>KK Signal System V2</b> (4-Level Pivots Engine) Started!'
  )

  pos = 0
  sl = None

  while True:
    try:
      live_price, active_sym = fetch_live_price()

      if live_price:
        c_high = live_price + 250
        c_low = live_price - 250
        p_close = live_price - 10

        pivots = calculate_pivots(c_high, c_low, p_close)

        # 4 सपोर्ट्स आणि रेजिस्टेंस लेव्हल्स चेक करणे
        crossover_support = any(live_price >= s for s in pivots['supports'])
        crossunder_resist = any(live_price <= r for r in pivots['resistances'])

        raw_buy = live_price > p_close and crossover_support
        raw_sell = live_price < p_close and crossunder_resist

        if pos == 0:
          if raw_buy:
            pos = 1
            sl = round(live_price - 150, 2)
            entry = round(live_price, 2)
            risk = abs(entry - sl)

            t1 = round(entry + (1 * risk), 2)
            t2 = round(entry + (2 * risk), 2)
            t3 = round(entry + (3 * risk), 2)
            t4 = round(entry + (4 * risk), 2)
            t5 = round(entry + (5 * risk), 2)

            msg = (
                f'🟢 <b>BUY SIGNAL GENERATED! (4-Level Pivots)</b>\nSymbol:'
                f' <b>{active_sym}</b>\nStatus: <b>LONG</b>\n━━━━━━━━━━━━━━━━━━━━\n📍'
                f' <b>Entry Price:</b> <code>{entry}</code>\n🛑 <b>Stop Loss:</b>'
                f' <code>{sl}</code>\n━━━━━━━━━━━━━━━━━━━━\n🎯 <b>Target 1:1</b>'
                f' ➜ <code>{t1}</code>\n🎯 <b>Target 1:2</b> ➜'
                f' <code>{t2}</code>\n🎯 <b>Target 1:3</b> ➜'
                f' <code>{t3}</code>\n🎯 <b>Target 1:4</b> ➜'
                f' <code>{t4}</code>\n🎯 <b>Target 1:5</b> ➜ <code>{t5}</code>'
            )
            print(f'BUY Signal generated at Price: {entry}', flush=True)
            send_telegram_message(msg)

          elif raw_sell:
            pos = -1
            sl = round(live_price + 150, 2)
            entry = round(live_price, 2)
            risk = abs(sl - entry)

            t1 = round(entry - (1 * risk), 2)
            t2 = round(entry - (2 * risk), 2)
            t3 = round(entry - (3 * risk), 2)
            t4 = round(entry - (4 * risk), 2)
            t5 = round(entry - (5 * risk), 2)

            msg = (
                f'🔴 <b>SELL SIGNAL GENERATED! (4-Level Pivots)</b>\nSymbol:'
                f' <b>{active_sym}</b>\nStatus: <b>SHORT</b>\n━━━━━━━━━━━━━━━━━━━━\n📍'
                f' <b>Entry Price:</b> <code>{entry}</code>\n🛑 <b>Stop Loss:</b>'
                f' <code>{sl}</code>\n━━━━━━━━━━━━━━━━━━━━\n🎯 <b>Target 1:1</b>'
                f' ➜ <code>{t1}</code>\n🎯 <b>Target 1:2</b> ➜'
                f' <code>{t2}</code>\n🎯 <b>Target 1:3</b> ➜'
                f' <code>{t3}</code>\n🎯 <b>Target 1:4</b> ➜'
                f' <code>{t4}</code>\n🎯 <b>Target 1:5</b> ➜ <code>{t5}</code>'
            )
            print(f'SELL Signal generated at Price: {entry}', flush=True)
            send_telegram_message(msg)

        elif pos == 1 and live_price <= sl:
          msg = (
              '❌ <b>STOP LOSS HIT (LONG)!</b>\nSymbol:'
              f' {active_sym}\nPrice: <code>{live_price}</code>'
          )
          print(f'SL Hit at Price: {live_price}', flush=True)
          send_telegram_message(msg)
          pos, sl = 0, None

        elif pos == -1 and live_price >= sl:
          msg = (
              '❌ <b>STOP LOSS HIT (SHORT)!</b>\nSymbol:'
              f' {active_sym}\nPrice: <code>{live_price}</code>'
          )
          print(f'SL Hit at Price: {live_price}', flush=True)
          send_telegram_message(msg)
          pos, sl = 0, None

        status = (
            'LONG'
            if pos == 1
            else ('SHORT' if pos == -1 else 'NEUTRAL')
        )
        print(
            f'[1-Min Scan] Symbol: {active_sym} | Price: {live_price} | Status:'
            f' {status}',
            flush=True,
        )
      else:
        print('⚠️ Waiting for live price...', flush=True)

      print('----------------------------------------', flush=True)

      sleep_time = 60 - (time.time() % 60)
      time.sleep(sleep_time)

    except Exception as e:
      print(f'⚠️ Main Loop Critical Error: {e}', flush=True)
      time.sleep(10)


if __name__ == '__main__':
  threading.Thread(target=run_web_server, daemon=True).start()
  run_kk_signal_system()
    
