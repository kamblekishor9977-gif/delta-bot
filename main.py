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
    self.wfile.write(b'KK Signal System V2 Debug Mode is Active & Running!')

  def log_message(self, format, *args):
    return


def run_web_server():
  port = int(os.environ.get('PORT', 10000))
  server = HTTPServer(('0.0.0.0', port), SimpleHandler)
  server.serve_forever()


BASE_URL = 'https://api.delta.exchange'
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
            data.get('pivots', {c: None for c in coins}),
        )
    except Exception as e:
      print(f'⚠️ Load State Error: {e}', flush=True)
  return (
      {c: 0 for c in coins},
      {c: None for c in coins},
      {c: None for c in coins},
      {c: None for c in coins},
      {c: None for c in coins},
  )


def save_state(pos, sl, entry, prev_close, pivots):
  try:
    with open(STATE_FILE, 'w') as f:
      json.dump(
          {
              'pos': pos,
              'sl': sl,
              'entry': entry,
              'prev_close': prev_close,
              'pivots': pivots,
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
    except:
      time.sleep(2)


def fetch_daily_pivots(symbol):
  try:
    # Delta Exchange V2 history candles endpoint check
    url = f'{BASE_URL}/v2/history/candles?resolution=1d&symbol={symbol}&limit=3'
    headers = {
        'User-Agent': 'Mozilla/5.0',
        'Accept': 'application/json',
        'Cache-Control': 'no-cache',
    }
    print(f'🔍 Fetching daily pivots for {symbol} from URL: {url}', flush=True)
    res = requests.get(url, headers=headers, timeout=10)
    print(f'🔍 Pivot API Status Code: {res.status_code}', flush=True)

    if res.status_code == 200:
      data = res.json()
      candles = data.get('result', [])
      print(f'🔍 Received {len(candles)} candles for pivots.', flush=True)
      if candles and len(candles) >= 2:
        prev_candle = candles[-2]
        prevHigh = float(prev_candle['high'])
        prevLow = float(prev_candle['low'])
        prevClose = float(prev_candle['close'])

        print(
            f'📊 Prev Day Data -> High: {prevHigh}, Low: {prevLow}, Close:'
            f' {prevClose}',
            flush=True,
        )

        p_std = (prevHigh + prevLow + prevClose) / 3.0
        r1_std = (2 * p_std) - prevLow
        s1_std = (2 * p_std) - prevHigh
        r2_std = p_std + (prevHigh - prevLow)
        s2_std = p_std - (prevHigh - prevLow)
        r3_std = prevHigh + 2 * (p_std - prevLow)
        s3_std = prevHigh - 2 * (prevHigh - prevLow)

        range_val = prevHigh - prevLow
        p_fib = p_std
        r1_fib = p_fib + (range_val * 0.382)
        r2_fib = p_fib + (range_val * 0.618)
        r3_fib = p_fib + (range_val * 1.000)
        s1_fib = p_fib - (range_val * 0.382)
        s2_fib = p_fib - (range_val * 0.618)
        s3_fib = p_fib - (range_val * 1.000)

        supports = [s1_fib, s2_fib, s3_fib, s1_std, s2_std, s3_std]
        resistances = [r1_fib, r2_fib, r3_fib, r1_std, r2_std, r3_std]
        return supports, resistances
  except Exception as e:
    print(f'⚠️ Error fetching daily pivots for {symbol}: {e}', flush=True)
  return None, None


def fetch_live_candles():
  timestamp = int(time.time())
  url = f'{BASE_URL}/v2/tickers?t={timestamp}'
  headers = {
      'User-Agent': 'Mozilla/5.0',
      'Accept': 'application/json',
      'Cache-Control': 'no-cache',
  }
  market_data = {}
  try:
    res = requests.get(url, headers=headers, timeout=10)
    if res.status_code == 200:
      data = res.json()
      if data.get('success') and data.get('result'):
        for ticker in data['result']:
          sym = ticker.get('symbol') or ticker.get('contract_symbol', '')
          c_type = ticker.get('contract_type', '')
          close_price = (
              ticker.get('close')
              or ticker.get('mark_price')
              or ticker.get('ltp')
              or ticker.get('spot_price')
          )
          high_price = (
              ticker.get('high_24h') or ticker.get('mark_high_24h') or close_price
          )
          low_price = (
              ticker.get('low_24h') or ticker.get('mark_low_24h') or close_price
          )
          open_price = ticker.get('open_24h') or close_price

          if c_type == 'perpetual' or sym in [
              'BTCUSDT',
              'ETHUSDT',
              'XAUTUSD',
              'BTC-USDT',
              'ETH-USDT',
              'XAUT-USD',
          ]:
            if close_price:
              c_val = float(close_price)
              h_val = float(high_price) if high_price else c_val
              l_val = float(low_price) if low_price else c_val
              o_val = float(open_price) if open_price else c_val

              candle_info = {
                  'close': c_val,
                  'high': h_val,
                  'low': l_val,
                  'open': o_val,
              }

              if ('BTC' in sym) and c_val > 10000:
                market_data['BTC-USDT'] = candle_info
              elif ('ETH' in sym) and c_val > 500:
                market_data['ETH-USDT'] = candle_info
              elif ('XAUT' in sym or 'XAU' in sym) and c_val > 1000:
                market_data['XAUTUSD'] = candle_info
  except Exception as e:
    print(f'⚠️ Live Price Fetch Exception: {e}', flush=True)
  return market_data


def run_kk_signal_system():
  print('🚀 KK Signal System V2 (Debug Mode) - Active!', flush=True)
  send_telegram_message(
      '🚀 <b>KK Signal System V2</b> Started in Debug Logging Mode!'
  )

  pos, sl, entry_price, last_close, pivots_cache = load_state()

  while True:
    try:
      print('🔄 Fetching live market candles...', flush=True)
      m_data = fetch_live_candles()
      if m_data:
        print(
            f'📊 Live data received for symbols: {list(m_data.keys())}',
            flush=True,
        )
        for active_sym, c_data in m_data.items():
          c_close = c_data['close']
          c_high = c_data['high']
          c_low = c_data['low']
          c_open = c_data['open']

          if active_sym not in pivots_cache or not pivots_cache[active_sym]:
            print(
                f'⚙️ Loading static pivots for symbol: {active_sym}', flush=True
            )
            # Delta exchange spot/futures symbol format check
            delta_sym = 'BTCUSDT' if 'BTC' in active_sym else active_sym
            supports, resistances = fetch_daily_pivots(delta_sym)
            if supports:
              pivots_cache[active_sym] = {
                  'supports': supports,
                  'resistances': resistances,
              }
              print(
                  f'✅ Pivots successfully loaded for {active_sym}', flush=True
              )
            else:
              print(
                  f'⚠️ Failed to fetch pivots for {active_sym}, retrying next'
                  ' cycle...',
                  flush=True,
              )
              continue

          supports = pivots_cache[active_sym]['supports']
          resistances = pivots_cache[active_sym]['resistances']

          prev_c = last_close.get(active_sym, None)
          if prev_c is None:
            last_close[active_sym] = c_close
            print(
                f'📌 Initializing previous close for {active_sym} at {c_close}',
                flush=True,
            )
            continue

          crossover_support = any(
              prev_c <= s and c_close > s for s in supports
          )
          crossunder_resist = any(
              prev_c >= r and c_close < r for r in resistances
          )

          is_green = c_close > c_open
          is_red = c_close < c_open

          raw_buy = is_green and crossover_support
          raw_sell = is_red and crossunder_resist

          current_pos = pos.get(active_sym, 0)
          current_sl = sl.get(active_sym, None)

          hit_sl = current_sl is not None and (
              (current_pos == 1 and c_low <= current_sl)
              or (current_pos == -1 and c_high >= current_sl)
          )

          if hit_sl:
            print(f'🛑 Stop loss hit triggered for {active_sym}', flush=True)
            if current_pos == 1:
              send_telegram_message(
                  f'❌ <b>STOP LOSS HIT (LONG)!</b>\nSymbol:'
                  f' <b>{active_sym}</b>\nPrice: <code>{c_close}</code>'
              )
            else:
              send_telegram_message(
                  f'❌ <b>STOP LOSS HIT (SHORT)!</b>\nSymbol:'
                  f' <b>{active_sym}</b>\nPrice: <code>{c_close}</code>'
              )

            pos[active_sym] = 0
            sl[active_sym] = None
            entry_price[active_sym] = None
            save_state(pos, sl, entry_price, last_close, pivots_cache)
            current_pos = 0

          if current_pos == 0:
            if raw_buy:
              print(f'🚀 Raw Buy condition met for {active_sym}!', flush=True)
              pos[active_sym] = 1
              sl[active_sym] = round(c_low, 2)
              entry_price[active_sym] = round(c_close, 2)

              entry = entry_price[active_sym]
              risk = abs(entry - sl[active_sym])

              t1 = round(entry + (1.0 * risk), 2)
              t2 = round(entry + (2.0 * risk), 2)
              t3 = round(entry + (3.0 * risk), 2)
              t4 = round(entry + (4.0 * risk), 2)
              t5 = round(entry + (5.0 * risk), 2)

              save_state(pos, sl, entry_price, last_close, pivots_cache)
              msg = (
                  f'🟢 <b>BUY SIGNAL GENERATED!</b>\nSymbol:'
                  f' <b>{active_sym}</b>\nStatus: <b>LONG</b>\n━━━━━━━━━━━━━━━━━━━━\n📍'
                  f' <b>Entry Price:</b> <code>{entry}</code>\n🛑 <b>Stop Loss'
                  f' (Low):</b> <code>{sl[active_sym]}</code>\n━━━━━━━━━━━━━━━━━━━━\n🎯'
                  f' <b>Target 1:1</b> ➜ <code>{t1}</code>\n🎯 <b>Target 1:2</b>'
                  f' ➜ <code>{t2}</code>\n🎯 <b>Target 1:3</b>'
                  f' ➜ <code>{t3}</code>\n🎯 <b>Target 1:4</b>'
                  f' ➜ <code>{t4}</code>\n🎯 <b>Target 1:5</b> ➜ <code>{t5}</code>'
              )
              send_telegram_message(msg)

            elif raw_sell:
              print(f'🔻 Raw Sell condition met for {active_sym}!', flush=True)
              pos[active_sym] = -1
              sl[active_sym] = round(c_high, 2)
              entry_price[active_sym] = round(c_close, 2)

              entry = entry_price[active_sym]
              risk = abs(entry - sl[active_sym])

              t1 = round(entry - (1.0 * risk), 2)
              t2 = round(entry - (2.0 * risk), 2)
              t3 = round(entry - (3.0 * risk), 2)
              t4 = round(entry - (4.0 * risk), 2)
              t5 = round(entry - (5.0 * risk), 2)

              save_state(pos, sl, entry_price, last_close, pivots_cache)
              msg = (
                  f'🔴 <b>SELL SIGNAL GENERATED!</b>\nSymbol:'
                  f' <b>{active_sym}</b>\nStatus: <b>SHORT</b>\n━━━━━━━━━━━━━━━━━━━━\n📍'
                  f' <b>Entry Price:</b> <code>{entry}</code>\n🛑 <b>Stop Loss'
                  f' (High):</b> <code>{sl[active_sym]}</code>\n━━━━━━━━━━━━━━━━━━━━\n🎯'
                  f' <b>Target 1:1</b> ➜ <code>{t1}</code>\n🎯 <b>Target 1:2</b>'
                  f' ➜ <code>{t2}</code>\n🎯 <b>Target 1:3</b>'
                  f' ➜ <code>{t3}</code>\n🎯 <b>Target 1:4</b>'
                  f' ➜ <code>{t4}</code>\n🎯 <b>Target 1:5</b> ➜ <code>{t5}</code>'
              )
              send_telegram_message(msg)

          last_close[active_sym] = c_close
          status = (
              'LONG'
              if pos[active_sym] == 1
              else ('SHORT' if pos[active_sym] == -1 else 'NEUTRAL')
          )
          print(
              f'[Scan] Symbol: {active_sym} | Price: {c_close} | Status:'
              f' {status}',
              flush=True,
          )
      else:
        print('⚠️ Waiting for live prices from Delta Exchange...', flush=True)

      print('----------------------------------------', flush=True)
      time.sleep(60)
    except Exception as e:
      print(f'⚠️ Main Loop Critical Error: {e}', flush=True)
      time.sleep(10)


if __name__ == '__main__':
  threading.Thread(target=run_web_server, daemon=True).start()
  run_kk_signal_system()
          
