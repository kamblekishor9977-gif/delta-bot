from datetime import datetime, timedelta
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
import requests

BASE_URL = 'https://api.delta.exchange'


class SimpleHandler(BaseHTTPRequestHandler):

  def do_GET(self):
    self.send_response(200)
    self.end_headers()
    self.wfile.write(b'KK Signal System V2 (Delta Engine) is Active & Running!')

  def log_message(self, format, *args):
    return


def run_web_server():
  port = int(os.environ.get('PORT', 10000))
  server = HTTPServer(('0.0.0.0', port), SimpleHandler)
  server.serve_forever()


TELEGRAM_BOT_TOKEN = '8895941463:AAF8I7ZgfDqcO8AlEdo_4JW8oup4JsnckPY'
TELEGRAM_CHAT_ID = '752964344'
STATE_FILE = 'trade_state.json'


def load_state():
  coins = ['BTC-USDT', 'ETH-USDT']
  if os.path.exists(STATE_FILE):
    try:
      with open(STATE_FILE, 'r') as f:
        data = json.load(f)
        return (
            data.get('pos', {c: 0 for c in coins}),
            data.get('sl', {c: None for c in coins}),
            data.get('entry', {c: None for c in coins}),
            data.get('prev_close', {c: None for c in coins}),
        )
    except Exception:
      pass
  return (
      {c: 0 for c in coins},
      {c: None for c in coins},
      {c: None for c in coins},
      {c: None for c in coins},
  )


def save_state(pos, sl, entry, prev_close):
  try:
    with open(STATE_FILE, 'w') as f:
      json.dump(
          {
              'pos': pos,
              'sl': sl,
              'entry': entry,
              'prev_close': prev_close,
          },
          f,
      )
  except Exception:
    pass


def send_telegram_message(message):
  url = f'https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage'
  payload = {'chat_id': TELEGRAM_CHAT_ID, 'text': message, 'parse_mode': 'HTML'}
  for attempt in range(3):
    try:
      res = requests.post(url, json=payload, timeout=15)
      if res.status_code == 200:
        break
    except Exception:
      time.sleep(2)


def fetch_market_data():
  ts = int(time.time() * 1000)
  url = f'{BASE_URL}/v2/tickers?_t={ts}'
  headers = {
      'User-Agent': 'Mozilla/5.0',
      'Cache-Control': 'no-cache, no-store, must-revalidate',
      'Pragma': 'no-cache',
  }
  market_info = {}
  try:
    res = requests.get(url, headers=headers, timeout=10)
    if res.status_code == 200:
      data = res.json()
      if data.get('success') and data.get('result'):
        for ticker in data['result']:
          sym = ticker.get('symbol', '')
          if sym in ['BTC-USDT', 'ETH-USDT']:
            c_price = (
                ticker.get('close')
                or ticker.get('mark_price')
                or ticker.get('ltp')
            )
            h_price = (
                ticker.get('high_24h')
                or ticker.get('mark_high_24h')
                or c_price
            )
            l_price = (
                ticker.get('low_24h')
                or ticker.get('mark_low_24h')
                or c_price
            )
            o_price = ticker.get('open_24h') or ticker.get('open') or c_price

            if c_price and float(c_price) > 0:
              market_info[sym] = {
                  'close': float(c_price),
                  'high': float(h_price),
                  'low': float(l_price),
                  'open': float(o_price),
                  'prevClose': float(o_price),
              }
  except Exception as e:
    print(f'⚠️ Price Fetch Exception: {e}', flush=True)
  return market_info


def calculate_pivots(prev_high, prev_low, prev_close):
  p_std = (prev_high + prev_low + prev_close) / 3.0
  r1_std = (2 * p_std) - prev_low
  s1_std = (2 * p_std) - prev_high
  r2_std = p_std + (prev_high - prev_low)
  s2_std = p_std - (prev_high - prev_low)
  r3_std = prev_high + 2 * (p_std - prev_low)
  s3_std = prev_high - 2 * (prev_high - prev_low)

  rng = prev_high - prev_low
  p_fib = p_std
  r1_fib = p_fib + (rng * 0.382)
  s1_fib = p_fib - (rng * 0.382)
  r2_fib = p_fib + (rng * 0.618)
  s2_fib = p_fib - (rng * 0.618)
  r3_fib = p_fib + (rng * 1.000)
  s3_fib = p_fib - (rng * 1.000)

  supports = [s1_fib, s2_fib, s3_fib, s1_std, s2_std, s3_std]
  resistances = [r1_fib, r2_fib, r3_fib, r1_std, r2_std, r3_std]
  return supports, resistances


def run_kk_signal_system():
  print('🚀 KK Signal System V2 (Live Engine) - Active!', flush=True)
  send_telegram_message('🚀 <b>KK Signal System V2</b> Engine Started!')

  pos_dict, sl_dict, entry_dict, last_close_dict = load_state()
  coins = ['BTC-USDT', 'ETH-USDT']

  while True:
    try:
      prices = fetch_market_data()

      if prices:
        for sym in coins:
          if sym not in prices:
            continue

          info = prices[sym]
          c_close = info['close']
          c_high = info['high']
          c_low = info['low']
          c_open = info['open']
          prevCloseVal = info['prevClose']

          prev_c = last_close_dict.get(sym)
          if prev_c is None:
            last_close_dict[sym] = c_close
            continue

          supports, resistances = calculate_pivots(
              c_high, c_low, prevCloseVal
          )

          isGreen = c_close > c_open
          isRed = c_close < c_open

          crossover_supp = any(
              (prev_c <= s and c_close > s) for s in supports
          ) or any((c_low <= s and c_close > s) for s in supports)
          crossunder_resist = any(
              (prev_c >= r and c_close < r) for r in resistances
          ) or any((c_high >= r and c_close < r) for r in resistances)

          rawBuy = isGreen and crossover_supp
          rawSell = isRed and crossunder_resist

          pos = pos_dict.get(sym, 0)
          sl = sl_dict.get(sym, None)
          entryPrice = entry_dict.get(sym, None)

          hitSL = sl is not None and (
              (pos == 1 and c_low <= sl) or (pos == -1 and c_high >= sl)
          )

          curPos = 0 if hitSL else pos
          curSl = None if hitSL else sl
          curEntry = None if hitSL else entryPrice

          if hitSL:
            if pos == 1:
              send_telegram_message(
                  f'❌ <b>STOP LOSS HIT (LONG)!</b>\nSymbol: <b>{sym}</b>\nPrice:'
                  f' <code>{c_close}</code>'
              )
            else:
              send_telegram_message(
                  f'❌ <b>STOP LOSS HIT (SHORT)!</b>\nSymbol: <b>{sym}</b>\nPrice:'
                  f' <code>{c_close}</code>'
              )
            print(f'Stop Loss Hit for {sym} at Price: {c_close}', flush=True)

          buyCond = (curPos == 0 or curPos == -1) and rawBuy and not hitSL
          sellCond = (curPos == 0 or curPos == 1) and rawSell and not hitSL

          new_pos = curPos
          if buyCond:
            new_pos = 1
          elif sellCond:
            new_pos = -1

          new_sl = c_low if buyCond else (c_high if sellCond else curSl)
          new_entry = c_close if (buyCond or sellCond) else curEntry

          if buyCond:
            risk = abs(new_entry - new_sl)
            t1 = round(new_entry + (risk * 1.0), 2)
            t2 = round(new_entry + (risk * 2.0), 2)
            t3 = round(new_entry + (risk * 3.0), 2)
            t4 = round(new_entry + (risk * 4.0), 2)
            t5 = round(new_entry + (risk * 5.0), 2)

            msg = (
                f'🟢 <b>BUY SIGNAL GENERATED!</b>\nSymbol:'
                f' <b>{sym}</b>\nStatus: <b>LONG</b>\n━━━━━━━━━━━━━━━━━━━━\n📍'
                f' <b>Entry Price:</b> <code>{new_entry}</code>\n🛑 <b>Stop Loss'
                f' (Low):</b> <code>{new_sl}</code>\n━━━━━━━━━━━━━━━━━━━━\n🎯'
                f' <b>Target 1:1</b> ➜ <code>{t1}</code>\n🎯 <b>Target 1:2</b>'
                f' ➜ <code>{t2}</code>\n🎯 <b>Target 1:3</b>'
                f' ➜ <code>{t3}</code>\n🎯 <b>Target 1:4</b>'
                f' ➜ <code>{t4}</code>\n🎯 <b>Target 1:5</b> ➜ <code>{t5}</code>'
            )
            print(f'BUY Signal generated for {sym} at Price: {new_entry}', flush=True)
            send_telegram_message(msg)

          elif sellCond:
            risk = abs(new_entry - new_sl)
            t1 = round(new_entry - (risk * 1.0), 2)
            t2 = round(new_entry - (risk * 2.0), 2)
            t3 = round(new_entry - (risk * 3.0), 2)
            t4 = round(new_entry - (risk * 4.0), 2)
            t5 = round(new_entry - (risk * 5.0), 2)

            msg = (
                f'🔴 <b>SELL SIGNAL GENERATED!</b>\nSymbol:'
                f' <b>{sym}</b>\nStatus: <b>SHORT</b>\n━━━━━━━━━━━━━━━━━━━━\n📍'
                f' <b>Entry Price:</b> <code>{new_entry}</code>\n🛑 <b>Stop Loss'
                f' (High):</b> <code>{new_sl}</code>\n━━━━━━━━━━━━━━━━━━━━\n🎯'
                f' <b>Target 1:1</b> ➜ <code>{t1}</code>\n🎯 <b>Target 1:2</b>'
                f' ➜ <code>{t2}</code>\n🎯 <b>Target 1:3</b>'
                f' ➜ <code>{t3}</code>\n🎯 <b>Target 1:4</b>'
                f' ➜ <code>{t4}</code>\n🎯 <b>Target 1:5</b> ➜ <code>{t5}</code>'
            )
            print(f'SELL Signal generated for {sym} at Price: {new_entry}', flush=True)
            send_telegram_message(msg)

          pos_dict[sym] = new_pos
          sl_dict[sym] = new_sl
          entry_dict[sym] = new_entry
          last_close_dict[sym] = c_close

          save_state(pos_dict, sl_dict, entry_dict, last_close_dict)

          status_str = (
              'LONG'
              if new_pos == 1
              else ('SHORT' if new_pos == -1 else 'NEUTRAL')
          )
          print(f'{sym} Live Price: {c_close} | Status: {status_str}', flush=True)
      else:
        print('⚠️ Waiting for market prices...', flush=True)

      sleep_time = 60 - (time.time() % 60)
      time.sleep(sleep_time)

    except Exception as e:
      print(f'⚠️ Main Loop Error: {e}', flush=True)
      time.sleep(10)


if __name__ == '__main__':
  threading.Thread(target=run_web_server, daemon=True).start()
  run_kk_signal_system()
  
