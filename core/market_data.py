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
    
    def fetch_order_book(self, symbol: str, limit: int = 10) -> Dict[str, Any]:
        try:
            self._rate_limit()
            order_book = self.exchange.fetch_order_book(symbol, limit)
            
            bids = order_book.get('bids', [])[:limit]
            asks = order_book.get('asks', [])[:limit]
            
            total_bid_volume = sum(bid[1] for bid in bids) if bids else 0
            total_ask_volume = sum(ask[1] for ask in asks) if asks else 0
            
            bid_ask_imbalance = 0.0
            if total_bid_volume + total_ask_volume > 0:
                bid_ask_imbalance = (total_bid_volume - total_ask_volume) / (total_bid_volume + total_ask_volume)
            
            best_bid = bids[0][0] if bids else None
            best_ask = asks[0][0] if asks else None
            spread = None
            spread_percent = None
            if best_bid and best_ask:
                spread = best_ask - best_bid
                spread_percent = (spread / best_ask) * 100
            
            bid_depth = []
            for bid in bids:
                price, volume = bid[0], bid[1]
                bid_depth.append({'price': price, 'volume': volume})
            
            ask_depth = []
            for ask in asks:
                price, volume = ask[0], ask[1]
                ask_depth.append({'price': price, 'volume': volume})
            
            return {
                'symbol': symbol,
                'best_bid': best_bid,
                'best_ask': best_ask,
                'spread': spread,
                'spread_percent': spread_percent,
                'bid_ask_imbalance': bid_ask_imbalance,
                'total_bid_volume': total_bid_volume,
                'total_ask_volume': total_ask_volume,
                'bid_depth': bid_depth,
                'ask_depth': ask_depth
            }
        except Exception as e:
            print(f"Error fetching order book for {symbol}: {e}")
            return {
                'symbol': symbol,
                'best_bid': None,
                'best_ask': None,
                'spread': None,
                'spread_percent': None,
                'bid_ask_imbalance': 0.0,
                'total_bid_volume': 0,
                'total_ask_volume': 0,
                'bid_depth': [],
                'ask_depth': []
            }
    
    def fetch_recent_trades(self, symbol: str, limit: int = 50) -> Dict[str, Any]:
        try:
            self._rate_limit()
            trades = self.exchange.fetch_trades(symbol, limit=limit)
            
            buy_volume = 0.0
            sell_volume = 0.0
            buy_count = 0
            sell_count = 0
            
            for trade in trades:
                if trade.get('side') == 'buy':
                    buy_volume += trade.get('amount', 0)
                    buy_count += 1
                else:
                    sell_volume += trade.get('amount', 0)
                    sell_count += 1
            
            total_volume = buy_volume + sell_volume
            buy_sell_ratio = buy_volume / sell_volume if sell_volume > 0 else float('inf') if buy_volume > 0 else 1.0
            
            avg_trade_size = total_volume / len(trades) if trades else 0
            
            large_trades = [t for t in trades if t.get('amount', 0) > avg_trade_size * 2]
            large_buy_volume = sum(t.get('amount', 0) for t in large_trades if t.get('side') == 'buy')
            large_sell_volume = sum(t.get('amount', 0) for t in large_trades if t.get('side') == 'sell')
            
            return {
                'symbol': symbol,
                'total_trades': len(trades),
                'buy_count': buy_count,
                'sell_count': sell_count,
                'buy_volume': buy_volume,
                'sell_volume': sell_volume,
                'total_volume': total_volume,
                'buy_sell_ratio': buy_sell_ratio,
                'avg_trade_size': avg_trade_size,
                'large_trade_count': len(large_trades),
                'large_buy_volume': large_buy_volume,
                'large_sell_volume': large_sell_volume
            }
        except Exception as e:
            print(f"Error fetching recent trades for {symbol}: {e}")
            return {
                'symbol': symbol,
                'total_trades': 0,
                'buy_count': 0,
                'sell_count': 0,
                'buy_volume': 0,
                'sell_volume': 0,
                'total_volume': 0,
                'buy_sell_ratio': 1.0,
                'avg_trade_size': 0,
                'large_trade_count': 0,
                'large_buy_volume': 0,
                'large_sell_volume': 0
            }
