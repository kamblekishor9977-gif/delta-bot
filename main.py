from datetime import datetime, timedelta
import json
import os
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import requests


class SimpleHandler(BaseHTTPRequestHandler):

  def do_GET(self):
    self.send_response(200)
    self.end_headers()
    self.wfile.write(
        b'KK Signal System V2 (Exact Daily Pivot Engine) is Active!'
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
STATE_FILE = 'trade_state.json'


def load_state():
  coins = ['BTC-USDT', 'ETH-USDT', 'XAUTUSD']
  if os.path.exists(STATE_FILE):
    try:
      with open(STATE_FILE, 'r') as f:
        data = json.load(f)
        return (
            data.get('pos', {c: 0 for c in coins}),
            data.get('sl', {c: None for c in coins}),
            data.get('entry', {c: None for c in coins}),
            data.get('prev_close', {c: None for c in coins}),
            data.get('daily_ohlc', {c: {} for c in coins}),
        )
    except Exception as e:
      print(f'⚠️ Load State Error: {e}', flush=True)
  return (
      {c: 0 for c in coins},
      {c: None for c in coins},
      {c: None for c in coins},
      {c: None for c in coins},
      {c: {} for c in coins},
  )


def save_state(pos, sl, entry, prev_close, daily_ohlc):
  try:
    with open(STATE_FILE, 'w') as f:
      json.dump(
          {
              'pos': pos,
              'sl': sl,
              'entry': entry,
              'prev_close': prev_close,
              'daily_ohlc': daily_ohlc,
          },
          f,
      )
  except Exception as e:
    print(f'⚠️ State Save Error: {e}', flush=True)


def send_telegram_message(message):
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


def fetch_btc_market_data():
  r_val = random.randint(1, 99999999)
  url = f'{BASE_URL}/v2/tickers?nocache={r_val}'
  headers = {'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'}
  try:
    res = requests.get(url, headers=headers, timeout=10)
    if res.status_code == 200:
      data = res.json()
      if data.get('success') and data.get('result'):
        for ticker in data['result']:
          sym = ticker.get('symbol', '')
          if sym in ['BTC-USDT', 'BTCUSDT', 'BTC_USDT'] or (
              'BTC' in sym and 'USDT' in sym
          ):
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
            o_price = ticker.get('open_24h') or c_price

            if c_price and float(c_price) > 10000:
              return {
                  'symbol': 'BTC-USDT',
                  'close': float(c_price),
                  'high': float(h_price),
                  'low': float(l_price),
                  'open': float(o_price),
              }
  except Exception as e:
    print(f'⚠️ Live Price Fetch Exception: {e}', flush=True)
  return None


def fetch_previous_day_ohlc():
  # Pine Script madhil request.security(..., "D", [high[1], low[1], close[1]]) sarkhe daily candles fetch karne sathi
  url = (
      f'{BASE_URL}/v2/candles?symbol=BTC-USDT&resolution=1D&limit=2'
  )
  try:
    res = requests.get(url, timeout=10)
    if res.status_code == 200:
      data = res.json()
      if data.get('success') and data.get('result'):
        candles = data['result']
        if len(candles) >= 2:
          # index -2 kinva [1] mhanje complete झालेली मागील दिवस (Previous Day) candle
          prev_candle = candles[-2]
          return {
              'prevHigh': float(prev_candle.get('high')),
              'prevLow': float(prev_candle.get('low')),
              'prevClose': float(prev_candle.get('close')),
          }
  except Exception as e:
    print(f'⚠️ Daily Candle Fetch Error: {e}', flush=True)
  return None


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
  print('🚀 KK Signal System V2 (Daily Pivot Engine) - Active!', flush=True)
  send_telegram_message(
      '🚀 <b>KK Signal System V2</b> Started with Daily Previous Pivots!'
  )

  pos_dict, sl_dict, entry_dict, last_close_dict, daily_ohlc_dict = load_state()
  active_sym = 'BTC-USDT'

  pos = pos_dict.get(active_sym, 0)
  sl = sl_dict.get(active_sym, None)
  entryPrice = entry_dict.get(active_sym, None)
  prev_c = last_close_dict.get(active_sym, None)

  while True:
    try:
      market_info = fetch_btc_market_data()
      daily_data = fetch_previous_day_ohlc()

      if market_info and daily_data:
        c_close = market_info['close']
        c_high = market_info['high']
        c_low = market_info['low']
        c_open = market_info['open']

        # Pine Script madhil [prevHigh, prevLow, prevClose]
        prevHigh = daily_data['prevHigh']
        prevLow = daily_data['prevLow']
        prevClose = daily_data['prevClose']

        if prev_c is None:
          prev_c = c_close
          last_close_dict[active_sym] = c_close
          continue

        # Exact Previous Day varun Pivots calculate karne
        supports, resistances = calculate_pivots(prevHigh, prevLow, prevClose)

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

        hitSL = sl is not None and (
            (pos == 1 and c_low <= sl) or (pos == -1 and c_high >= sl)
        )

        curPos = 0 if hitSL else pos
        curSl = None if hitSL else sl
        curEntry = None if hitSL else entryPrice

        if hitSL:
          if pos == 1:
            send_telegram_message(
                f'❌ <b>STOP LOSS HIT (LONG)!</b>\nSymbol:'
                f' <b>{active_sym}</b>\nPrice: <code>{c_close}</code>'
            )
          else:
            send_telegram_message(
                f'❌ <b>STOP LOSS HIT (SHORT)!</b>\nSymbol:'
                f' <b>{active_sym}</b>\nPrice: <code>{c_close}</code>'
            )
          print(f'Stop Loss Hit at Price: {c_close}', flush=True)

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
              f' <b>{active_sym}</b>\nStatus: <b>LONG</b>\n━━━━━━━━━━━━━━━━━━━━\n📍'
              f' <b>Entry Price:</b> <code>{new_entry}</code>\n🛑 <b>Stop Loss'
              f' (Low):</b> <code>{new_sl}</code>\n━━━━━━━━━━━━━━━━━━━━\n🎯'
              f' <b>Target 1:1</b> ➜ <code>{t1}</code>\n🎯 <b>Target 1:2</b>'
              f' ➜ <code>{t2}</code>\n🎯 <b>Target 1:3</b>'
              f' ➜ <code>{t3}</code>\n🎯 <b>Target 1:4</b>'
              f' ➜ <code>{t4}</code>\n🎯 <b>Target 1:5</b> ➜ <code>{t5}</code>'
          )
          print(f'BUY Signal generated at Price: {new_entry}', flush=True)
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
              f' <b>{active_sym}</b>\nStatus: <b>SHORT</b>\n━━━━━━━━━━━━━━━━━━━━\n📍'
              f' <b>Entry Price:</b> <code>{new_entry}</code>\n🛑 <b>Stop Loss'
              f' (High):</b> <code>{new_sl}</code>\n━━━━━━━━━━━━━━━━━━━━\n🎯'
              f' <b>Target 1:1</b> ➜ <code>{t1}</code>\n🎯 <b>Target 1:2</b>'
              f' ➜ <code>{t2}</code>\n🎯 <b>Target 1:3</b>'
              f' ➜ <code>{t3}</code>\n🎯 <b>Target 1:4</b>'
              f' ➜ <code>{t4}</code>\n🎯 <b>Target 1:5</b> ➜ <code>{t5}</code>'
          )
          print(f'SELL Signal generated at Price: {new_entry}', flush=True)
          send_telegram_message(msg)

        pos = new_pos
        sl = new_sl
        entryPrice = new_entry
        prev_c = c_close

        pos_dict[active_sym] = pos
        sl_dict[active_sym] = sl
        entry_dict[active_sym] = entryPrice
        last_close_dict[active_sym] = prev_c
        save_state(
            pos_dict, sl_dict, entry_dict, last_close_dict, daily_ohlc_dict
        )

        status_str = (
            'LONG' if pos == 1 else ('SHORT' if pos == -1 else 'NEUTRAL')
        )
        print(
            f'[1-Min Scan] Symbol: {active_sym} | Price: {c_close} | PrevH:'
            f' {prevHigh} | PrevL: {prevLow} | Status: {status_str}',
            flush=True,
        )
      else:
        print('⚠️ Waiting for live price or daily candles...', flush=True)

      print('----------------------------------------', flush=True)
      sleep_time = 60 - (time.time() % 60)
      time.sleep(sleep_time)

    except Exception as e:
      print(f'⚠️ Main Loop Critical Error: {e}', flush=True)
      time.sleep(10)


if __name__ == '__main__':
  threading.Thread(target=run_web_server, daemon=True).start()
  run_kk_signal_system()
  
