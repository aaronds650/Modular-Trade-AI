import requests
import time
from typing import Dict, Any, Optional, List
from datetime import datetime

import config


class CoinGeckoFetcher:
    BASE_URL = "https://api.coingecko.com/api/v3"
    
    SYMBOL_TO_ID = {
        'BTC': 'bitcoin',
        'ETH': 'ethereum',
        'SOL': 'solana',
        'USDT': 'tether',
        'XRP': 'ripple',
        'ADA': 'cardano',
        'DOGE': 'dogecoin',
        'AVAX': 'avalanche-2',
        'DOT': 'polkadot',
        'LINK': 'chainlink',
        'MATIC': 'matic-network',
        'UNI': 'uniswap',
        'ATOM': 'cosmos',
        'LTC': 'litecoin'
    }
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'Accept': 'application/json',
            'User-Agent': 'AI-Trading-Engine/1.0'
        })
        self.last_request_time = 0
        self.rate_limit_delay = 1.5
    
    def _rate_limit(self):
        elapsed = time.time() - self.last_request_time
        if elapsed < self.rate_limit_delay:
            time.sleep(self.rate_limit_delay - elapsed)
        self.last_request_time = time.time()
    
    def _request(self, endpoint: str, params: Dict = None) -> Optional[Dict]:
        self._rate_limit()
        try:
            url = f"{self.BASE_URL}/{endpoint}"
            response = self.session.get(url, params=params, timeout=15)
            if response.status_code == 200:
                return response.json()
            elif response.status_code == 429:
                print(f"[CoinGecko] Rate limited, waiting...")
                time.sleep(60)
                return None
            else:
                print(f"[CoinGecko] Error {response.status_code}: {response.text[:100]}")
                return None
        except Exception as e:
            print(f"[CoinGecko] Request error: {e}")
            return None
    
    def get_global_market_data(self) -> Dict[str, Any]:
        data = self._request("global")
        if not data or 'data' not in data:
            return self._empty_market_data()
        
        global_data = data['data']
        
        return {
            'btc_dominance': round(global_data.get('market_cap_percentage', {}).get('btc', 0), 2),
            'eth_dominance': round(global_data.get('market_cap_percentage', {}).get('eth', 0), 2),
            'total_market_cap_usd': global_data.get('total_market_cap', {}).get('usd', 0),
            'total_24h_volume_usd': global_data.get('total_volume', {}).get('usd', 0),
            'market_cap_change_24h': round(global_data.get('market_cap_change_percentage_24h_usd', 0), 2),
            'active_cryptocurrencies': global_data.get('active_cryptocurrencies', 0),
            'updated_at': datetime.utcnow().isoformat()
        }
    
    def _empty_market_data(self) -> Dict[str, Any]:
        return {
            'btc_dominance': None,
            'eth_dominance': None,
            'total_market_cap_usd': None,
            'total_24h_volume_usd': None,
            'market_cap_change_24h': None,
            'active_cryptocurrencies': None,
            'updated_at': datetime.utcnow().isoformat(),
            'error': 'Failed to fetch global market data'
        }
    
    def get_top_gainers_losers(self, limit: int = 5) -> Dict[str, List]:
        data = self._request("coins/markets", {
            'vs_currency': 'usd',
            'order': 'market_cap_desc',
            'per_page': 100,
            'page': 1,
            'sparkline': 'false',
            'price_change_percentage': '24h'
        })
        
        if not data:
            return {'top_gainers': [], 'top_losers': []}
        
        sorted_by_change = sorted(
            [c for c in data if c.get('price_change_percentage_24h') is not None],
            key=lambda x: x.get('price_change_percentage_24h', 0),
            reverse=True
        )
        
        gainers = [
            {
                'symbol': c['symbol'].upper(),
                'name': c['name'],
                'change_24h': round(c['price_change_percentage_24h'], 2),
                'price': c['current_price']
            }
            for c in sorted_by_change[:limit]
        ]
        
        losers = [
            {
                'symbol': c['symbol'].upper(),
                'name': c['name'],
                'change_24h': round(c['price_change_percentage_24h'], 2),
                'price': c['current_price']
            }
            for c in sorted_by_change[-limit:][::-1]
        ]
        
        return {'top_gainers': gainers, 'top_losers': losers}
    
    def get_coin_data(self, symbol: str) -> Optional[Dict[str, Any]]:
        coin_id = self.SYMBOL_TO_ID.get(symbol.upper())
        if not coin_id:
            return None
        
        data = self._request(f"coins/{coin_id}", {
            'localization': 'false',
            'tickers': 'false',
            'market_data': 'true',
            'community_data': 'true',
            'developer_data': 'false',
            'sparkline': 'false'
        })
        
        if not data:
            return None
        
        market_data = data.get('market_data', {})
        community_data = data.get('community_data', {})
        
        return {
            'symbol': symbol.upper(),
            'name': data.get('name'),
            'market_cap_rank': data.get('market_cap_rank'),
            'current_price': market_data.get('current_price', {}).get('usd'),
            'market_cap': market_data.get('market_cap', {}).get('usd'),
            'total_volume': market_data.get('total_volume', {}).get('usd'),
            'price_change_24h': market_data.get('price_change_percentage_24h'),
            'price_change_7d': market_data.get('price_change_percentage_7d'),
            'price_change_30d': market_data.get('price_change_percentage_30d'),
            'ath': market_data.get('ath', {}).get('usd'),
            'ath_change_percentage': market_data.get('ath_change_percentage', {}).get('usd'),
            'circulating_supply': market_data.get('circulating_supply'),
            'total_supply': market_data.get('total_supply'),
            'twitter_followers': community_data.get('twitter_followers'),
            'reddit_subscribers': community_data.get('reddit_subscribers'),
            'sentiment_votes_up': data.get('sentiment_votes_up_percentage'),
            'sentiment_votes_down': data.get('sentiment_votes_down_percentage')
        }
    
    def get_on_chain_metrics(self, symbol: str) -> Dict[str, Any]:
        coin_data = self.get_coin_data(symbol)
        if not coin_data:
            return {
                'symbol': symbol,
                'holder_concentration': None,
                'exchange_flow_estimate': None,
                'whale_activity': None,
                'error': 'Unable to fetch on-chain data'
            }
        
        volume = coin_data.get('total_volume', 0) or 0
        market_cap = coin_data.get('market_cap', 1) or 1
        volume_to_mcap = (volume / market_cap) * 100 if market_cap > 0 else 0
        
        price_change = coin_data.get('price_change_24h', 0) or 0
        
        if volume_to_mcap > 15:
            whale_activity = 'high'
        elif volume_to_mcap > 8:
            whale_activity = 'moderate'
        else:
            whale_activity = 'low'
        
        if volume_to_mcap > 10 and price_change < -3:
            exchange_flow = 'inflow_heavy'
        elif volume_to_mcap > 10 and price_change > 3:
            exchange_flow = 'outflow_heavy'
        else:
            exchange_flow = 'balanced'
        
        return {
            'symbol': symbol,
            'volume_to_mcap_ratio': round(volume_to_mcap, 2),
            'whale_activity': whale_activity,
            'exchange_flow_estimate': exchange_flow,
            'price_momentum_24h': round(price_change, 2) if price_change else None,
            'social_score': coin_data.get('twitter_followers', 0),
            'sentiment_positive': coin_data.get('sentiment_votes_up'),
            'sentiment_negative': coin_data.get('sentiment_votes_down')
        }
    
    def get_market_structure(self) -> Dict[str, Any]:
        global_data = self.get_global_market_data()
        gainers_losers = self.get_top_gainers_losers(5)
        
        return {
            **global_data,
            **gainers_losers
        }
    
    def get_all_trading_symbols_data(self) -> Dict[str, Dict]:
        results = {}
        for symbol in config.TRADING_SYMBOLS:
            base = symbol.split('/')[0]
            on_chain = self.get_on_chain_metrics(base)
            results[symbol] = on_chain
        return results
