import os
import time
import ccxt
from typing import Dict, List, Optional, Any

import config


class MarketDataFetcher:
    def __init__(self, api_key_env: str, api_secret_env: str):
        api_key = os.getenv(api_key_env)
        api_secret = os.getenv(api_secret_env)
        
        self.exchange = ccxt.kraken({
            'apiKey': api_key,
            'secret': api_secret,
            'enableRateLimit': True,
        })
        self.rate_limit_delay = config.RATE_LIMIT_DELAY
    
    def _rate_limit(self):
        time.sleep(self.rate_limit_delay)
    
    def fetch_candles(self, symbol: str, timeframe: str = None, limit: int = None) -> List[Dict]:
        timeframe = timeframe or config.CANDLE_TIMEFRAME
        limit = limit or config.CANDLE_LIMIT
        
        try:
            self._rate_limit()
            ohlcv = self.exchange.fetch_ohlcv(symbol, timeframe, limit=limit)
            
            candles = []
            for candle in ohlcv:
                candles.append({
                    'timestamp': candle[0],
                    'open': candle[1],
                    'high': candle[2],
                    'low': candle[3],
                    'close': candle[4],
                    'volume': candle[5]
                })
            return candles
        except Exception as e:
            print(f"Error fetching candles for {symbol}: {e}")
            return []
    
    def fetch_balance(self) -> Dict[str, Any]:
        try:
            self._rate_limit()
            balance = self.exchange.fetch_balance()
            
            result = {
                'free': {},
                'used': {},
                'total': {}
            }
            
            currencies = ['USDT', 'BTC', 'ETH', 'SOL']
            for currency in currencies:
                result['free'][currency] = balance.get('free', {}).get(currency, 0.0) or 0.0
                result['used'][currency] = balance.get('used', {}).get(currency, 0.0) or 0.0
                result['total'][currency] = balance.get('total', {}).get(currency, 0.0) or 0.0
            
            return result
        except Exception as e:
            print(f"Error fetching balance: {e}")
            return {'free': {}, 'used': {}, 'total': {}}
    
    def fetch_ticker(self, symbol: str) -> Optional[Dict]:
        try:
            self._rate_limit()
            ticker = self.exchange.fetch_ticker(symbol)
            return {
                'symbol': symbol,
                'last': ticker.get('last'),
                'bid': ticker.get('bid'),
                'ask': ticker.get('ask'),
                'high': ticker.get('high'),
                'low': ticker.get('low'),
                'volume': ticker.get('baseVolume')
            }
        except Exception as e:
            print(f"Error fetching ticker for {symbol}: {e}")
            return None
    
    def fetch_open_positions(self) -> List[Dict]:
        try:
            self._rate_limit()
            balance = self.exchange.fetch_balance()
            positions = []
            
            for symbol in config.TRADING_SYMBOLS:
                base_currency = symbol.split('/')[0]
                amount = balance.get('total', {}).get(base_currency, 0.0) or 0.0
                
                if amount > 0:
                    ticker = self.fetch_ticker(symbol)
                    if ticker:
                        current_price = ticker.get('last', 0)
                        positions.append({
                            'symbol': symbol,
                            'size': amount,
                            'entry_price': None,
                            'current_price': current_price,
                            'unrealized_pnl': None
                        })
            
            return positions
        except Exception as e:
            print(f"Error fetching open positions: {e}")
            return []
    
    def calculate_total_account_value(self) -> float:
        try:
            balance = self.fetch_balance()
            total_value = balance['total'].get('USDT', 0.0)
            
            for symbol in config.TRADING_SYMBOLS:
                base_currency = symbol.split('/')[0]
                amount = balance['total'].get(base_currency, 0.0)
                
                if amount > 0:
                    ticker = self.fetch_ticker(symbol)
                    if ticker and ticker.get('last'):
                        total_value += amount * ticker['last']
            
            return total_value
        except Exception as e:
            print(f"Error calculating total account value: {e}")
            return 0.0
