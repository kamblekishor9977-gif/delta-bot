import time
import pandas as pd
import pandas_ta as ta
from delta_rest_client import DeltaRestClient, OrderType
import os

API_KEY = os.environ.get("DELTA_API_KEY")
API_SECRET = os.environ.get("DELTA_API_SECRET")

delta_client = DeltaRestClient(
    base_url='https://api.india.delta.exchange',
    api_key=API_KEY,
    api_secret=API_SECRET
)

PRODUCT_ID = 27  # BTCUSD Product ID

def run_bot():
    print("Delta Exchange Bot Started on Cloud...")
    
    while True:
        try:
            res = delta_client.request("GET", "/v2/chart/history?symbol=BTCUSD&resolution=5m")
            data = res.json().get('result', [])
            
            if data:
                df = pd.DataFrame(data)
                df = df[['t', 'o', 'h', 'l', 'c', 'v']]
                df.columns = ['time', 'open', 'high', 'low', 'close', 'volume']
                df['close'] = df['close'].astype(float)

                df['EMA9'] = ta.ema(df['close'], length=9)
                df['EMA21'] = ta.ema(df['close'], length=21)

                curr = df.iloc[-2]
                prev = df.iloc[-3]

                buy_cond = (prev['EMA9'] <= prev['EMA21']) and (curr['EMA9'] > curr['EMA21'])
                sell_cond = (prev['EMA9'] >= prev['EMA21']) and (curr['EMA9'] < curr['EMA21'])

                if buy_cond:
                    print("BUY Signal Triggered!")
                elif sell_cond:
                    print("SELL Signal Triggered!")

        except Exception as e:
            print(f"Error: {e}")

        time.sleep(30)

if __name__ == "__main__":
    run_bot()
  
